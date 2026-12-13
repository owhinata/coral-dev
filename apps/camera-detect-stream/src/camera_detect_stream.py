#!/usr/bin/env python3
"""Camera -> Edge TPU object detection -> MJPEG over HTTP.

Captures UYVY frames from the CSI camera (OV5645) with V4L2, runs an SSD
detection model on the Edge TPU, draws the results on the frame and serves
the stream to web browsers.

The capture buffers are DMA memory that arm64 maps into user space as
non-cacheable, so reading them is about 15 times slower than ordinary memory
(see docs/*/technical/linux_mainline_port.md). The capture thread therefore
reads each buffer exactly once, copies only the rows it needs into ordinary
memory, and gives the buffer back to the driver straight away. Everything
else (color conversion, resize, drawing, JPEG) works on the copy.
"""

import argparse
import fcntl
import json
import mmap
import os
import select
import signal
import struct
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np
from pycoral.adapters import common, detect
from pycoral.utils.dataset import read_label_file
from pycoral.utils.edgetpu import make_interpreter

# V4L2 ioctls and constants for a 64-bit kernel (linux/videodev2.h).
VIDIOC_S_FMT = 0xC0D05605
VIDIOC_REQBUFS = 0xC0145608
VIDIOC_QUERYBUF = 0xC0585609
VIDIOC_QBUF = 0xC058560F
VIDIOC_DQBUF = 0xC0585611
VIDIOC_STREAMON = 0x40045612
VIDIOC_STREAMOFF = 0x40045613
V4L2_BUF_TYPE_VIDEO_CAPTURE = 1
V4L2_MEMORY_MMAP = 1
V4L2_FIELD_NONE = 1
V4L2_PIX_FMT_UYVY = int.from_bytes(b'UYVY', 'little')
V4L2_BUFFER_SIZE = 88

# Sensor modes of the mainline ov5645 driver.
SENSOR_MODES = {'1280x960': (1280, 960), '1920x1080': (1920, 1080),
                '2592x1944': (2592, 1944)}

MEDIA_ENTITIES = ('ov5645 1-003c', 'imx8mq-mipi-csi2 30a70000.csi', 'csi')


def setup_pipeline(media_dev, width, height):
  """Sets the same format on every stage of the media controller pipeline."""
  fmt = f'UYVY8_1X16/{width}x{height}'
  for entity in MEDIA_ENTITIES:
    subprocess.run(
        ['media-ctl', '-d', media_dev, '-V', f"'{entity}':0 [fmt:{fmt} field:none]"],
        check=True)


class Camera:
  """V4L2 mmap capture that copies each frame out of the driver buffer once."""

  def __init__(self, device, width, height, num_buffers=4):
    self.width, self.height = width, height
    self.fd = os.open(device, os.O_RDWR | os.O_NONBLOCK)
    fmt = bytearray(208)
    struct.pack_into('I', fmt, 0, V4L2_BUF_TYPE_VIDEO_CAPTURE)
    struct.pack_into('4I', fmt, 8, width, height, V4L2_PIX_FMT_UYVY,
                     V4L2_FIELD_NONE)
    fcntl.ioctl(self.fd, VIDIOC_S_FMT, fmt)
    got = struct.unpack_from('3I', fmt, 8)
    if got != (width, height, V4L2_PIX_FMT_UYVY):
      raise RuntimeError(f'camera refused {width}x{height} UYVY, got {got}')

    req = bytearray(20)
    struct.pack_into('3I', req, 0, num_buffers, V4L2_BUF_TYPE_VIDEO_CAPTURE,
                     V4L2_MEMORY_MMAP)
    fcntl.ioctl(self.fd, VIDIOC_REQBUFS, req)
    count = struct.unpack_from('I', req, 0)[0]
    self.maps = []
    for index in range(count):
      buf = self._buffer(index)
      fcntl.ioctl(self.fd, VIDIOC_QUERYBUF, buf)
      offset = struct.unpack_from('I', buf, 64)[0]
      length = struct.unpack_from('I', buf, 72)[0]
      self.maps.append(mmap.mmap(self.fd, length, mmap.MAP_SHARED,
                                 mmap.PROT_READ, offset=offset))
      fcntl.ioctl(self.fd, VIDIOC_QBUF, self._buffer(index))
    fcntl.ioctl(self.fd, VIDIOC_STREAMON,
                struct.pack('i', V4L2_BUF_TYPE_VIDEO_CAPTURE))

  @staticmethod
  def _buffer(index=0):
    buf = bytearray(V4L2_BUFFER_SIZE)
    struct.pack_into('2I', buf, 0, index, V4L2_BUF_TYPE_VIDEO_CAPTURE)
    struct.pack_into('I', buf, 60, V4L2_MEMORY_MMAP)
    return buf

  def read(self, step=1, timeout=2.0):
    """Returns (sequence, macropixels, copy_seconds) for the next frame.

    macropixels has shape (height/step, width/2, 4) holding [U, Y0, V, Y1].
    Only every step-th row is read from the driver buffer.
    """
    if not select.select([self.fd], [], [], timeout)[0]:
      raise TimeoutError('no frame from the camera')
    buf = self._buffer()
    fcntl.ioctl(self.fd, VIDIOC_DQBUF, buf)
    index = struct.unpack_from('I', buf, 0)[0]
    sequence = struct.unpack_from('I', buf, 56)[0]
    view = np.frombuffer(self.maps[index], np.uint8,
                         self.width * self.height * 2)
    rows = view.reshape(self.height, self.width // 2, 4)
    # The one and only read of the driver buffer.
    t0 = time.perf_counter()
    frame = np.array(rows[::step])
    copy_seconds = time.perf_counter() - t0
    del view, rows
    fcntl.ioctl(self.fd, VIDIOC_QBUF, self._buffer(index))
    return sequence, frame, copy_seconds

  def close(self):
    try:
      fcntl.ioctl(self.fd, VIDIOC_STREAMOFF,
                  struct.pack('i', V4L2_BUF_TYPE_VIDEO_CAPTURE))
    finally:
      for m in self.maps:
        m.close()
      os.close(self.fd)


def to_bgr(macropixels, step):
  """Converts [U, Y0, V, Y1] macropixels (ordinary memory) to BGR."""
  if step == 1:
    h, w2, _ = macropixels.shape
    return cv2.cvtColor(macropixels.reshape(h, w2 * 2, 2),
                        cv2.COLOR_YUV2BGR_UYVY)
  # Rows were already skipped while copying; skip columns the same way by
  # keeping one luma sample per macropixel.
  src = np.ascontiguousarray(macropixels[:, ::step // 2])
  yuv = np.empty(src.shape[:2] + (3,), np.uint8)
  cv2.mixChannels([src], [yuv], [1, 0, 0, 1, 2, 2])  # [U, Y0, V, Y1] -> YUV
  return cv2.cvtColor(yuv, cv2.COLOR_YUV2BGR)


class Rate:
  """Events per second over a sliding window."""

  def __init__(self, window=2.0):
    self.window, self.times = window, []

  def tick(self):
    now = time.monotonic()
    self.times.append(now)
    while self.times and self.times[0] < now - self.window:
      self.times.pop(0)

  def value(self):
    if len(self.times) < 2:
      return 0.0
    return (len(self.times) - 1) / (self.times[-1] - self.times[0])


class Shared:
  """State shared between the capture, inference and HTTP threads."""

  def __init__(self):
    self.stop = threading.Event()
    self.frame_cond = threading.Condition()
    self.frame = None           # newest (sequence, macropixels)
    self.jpeg_cond = threading.Condition()
    self.jpeg = None            # newest encoded frame
    self.jpeg_id = 0
    self.stats = {}
    self.error = None


def capture_loop(camera, step, shared):
  rate, missed, last, copy_ms, frames = Rate(), 0, None, 0.0, 0
  try:
    while not shared.stop.is_set():
      sequence, frame, copy_seconds = camera.read(step)
      frames += 1
      copy_ms += (1e3 * copy_seconds - copy_ms) / min(frames, 30)
      if last is not None and sequence > last + 1:
        missed += sequence - last - 1
      last = sequence
      rate.tick()
      with shared.frame_cond:
        shared.frame = (sequence, frame)
        shared.stats.update(capture_fps=round(rate.value(), 1),
                            driver_missed_frames=missed,
                            buffer_copy_ms=round(copy_ms, 1))
        shared.frame_cond.notify_all()
  except Exception as e:  # pylint: disable=broad-except
    shared.error = e
    shared.stop.set()
    with shared.frame_cond:
      shared.frame_cond.notify_all()


def draw(image, objs, labels, text):
  for obj in objs:
    b = obj.bbox
    label = f'{labels.get(obj.id, obj.id)} {obj.score:.2f}'
    cv2.rectangle(image, (b.xmin, b.ymin), (b.xmax, b.ymax), (0, 255, 0), 2)
    (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    y = max(b.ymin, th + 4)
    cv2.rectangle(image, (b.xmin, y - th - 4), (b.xmin + tw + 4, y),
                  (0, 255, 0), -1)
    cv2.putText(image, label, (b.xmin + 2, y - 3), cv2.FONT_HERSHEY_SIMPLEX,
                0.5, (0, 0, 0), 1, cv2.LINE_AA)
  # Status line at the bottom left, clear of labels on boxes at the top.
  origin = (8, image.shape[0] - 10)
  cv2.putText(image, text, origin, cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0),
              3, cv2.LINE_AA)
  cv2.putText(image, text, origin, cv2.FONT_HERSHEY_SIMPLEX, 0.5,
              (255, 255, 255), 1, cv2.LINE_AA)


def inference_loop(args, step, shared):
  labels = read_label_file(args.labels) if args.labels else {}
  interpreter = make_interpreter(args.model, device=args.device)
  interpreter.allocate_tensors()
  rate, last_sequence, frames = Rate(), -1, 0
  times = {'convert': 0.0, 'inference': 0.0, 'draw_encode': 0.0}
  quality = [cv2.IMWRITE_JPEG_QUALITY, args.jpeg_quality]
  while not shared.stop.is_set():
    with shared.frame_cond:
      while (shared.frame is None or shared.frame[0] == last_sequence):
        if shared.stop.is_set():
          return
        shared.frame_cond.wait(0.5)
      last_sequence, macropixels = shared.frame

    t0 = time.perf_counter()
    image = to_bgr(macropixels, step)
    # Shrink first, then swap channels on the small image.
    _, scale = common.set_resized_input(
        interpreter, (image.shape[1], image.shape[0]),
        lambda size: cv2.cvtColor(cv2.resize(image, size), cv2.COLOR_BGR2RGB))
    t1 = time.perf_counter()
    interpreter.invoke()
    objs = detect.get_objects(interpreter, args.threshold, scale)
    t2 = time.perf_counter()
    rate.tick()
    draw(image, objs, labels,
         f'{rate.value():.1f} fps  inference {1e3 * (t2 - t1):.1f} ms')
    ok, jpeg = cv2.imencode('.jpg', image, quality)
    t3 = time.perf_counter()
    if not ok:
      continue

    frames += 1
    for key, dt in (('convert', t1 - t0), ('inference', t2 - t1),
                    ('draw_encode', t3 - t2)):
      times[key] += (1e3 * dt - times[key]) / min(frames, 30)
    with shared.jpeg_cond:
      shared.jpeg = jpeg.tobytes()
      shared.jpeg_id += 1
      shared.stats.update(
          processed_fps=round(rate.value(), 1), frames=frames,
          size=f'{image.shape[1]}x{image.shape[0]}',
          ms={k: round(v, 1) for k, v in times.items()},
          objects=[{'label': labels.get(o.id, str(o.id)),
                    'score': round(float(o.score), 2)} for o in objs])
      shared.jpeg_cond.notify_all()


INDEX_HTML = b"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Coral camera detection</title>
<style>
body { font-family: sans-serif; margin: 1em; background: #111; color: #eee; }
img { max-width: 100%; border: 1px solid #444; }
pre { font-size: 0.9em; }
</style></head><body>
<h3>Coral Dev Board: camera + Edge TPU object detection</h3>
<img src="/stream" alt="stream">
<pre id="stats"></pre>
<script>
async function poll() {
  try {
    const r = await fetch('/stats');
    document.getElementById('stats').textContent =
        JSON.stringify(await r.json(), null, 1);
  } catch (e) {}
  setTimeout(poll, 1000);
}
poll();
</script></body></html>
"""


def make_handler(shared):
  class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *_):
      pass

    def _send(self, content_type, body):
      self.send_response(200)
      self.send_header('Content-Type', content_type)
      self.send_header('Content-Length', str(len(body)))
      self.send_header('Cache-Control', 'no-store')
      self.end_headers()
      self.wfile.write(body)

    def _wait_jpeg(self, last_id):
      with shared.jpeg_cond:
        while shared.jpeg_id == last_id and not shared.stop.is_set():
          shared.jpeg_cond.wait(0.5)
        return shared.jpeg_id, shared.jpeg

    def do_GET(self):  # pylint: disable=invalid-name
      path = self.path.split('?')[0]
      if path == '/':
        self._send('text/html; charset=utf-8', INDEX_HTML)
      elif path == '/stats':
        self._send('application/json', json.dumps(shared.stats).encode())
      elif path == '/snapshot.jpg':
        _, jpeg = self._wait_jpeg(0)
        if jpeg is None:
          self.send_error(503)
        else:
          self._send('image/jpeg', jpeg)
      elif path == '/stream':
        self.send_response(200)
        self.send_header('Content-Type',
                         'multipart/x-mixed-replace; boundary=frame')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        last_id = 0
        try:
          while not shared.stop.is_set():
            last_id, jpeg = self._wait_jpeg(last_id)
            if jpeg is None:
              continue
            self.wfile.write(b'--frame\r\nContent-Type: image/jpeg\r\n'
                             b'Content-Length: %d\r\n\r\n' % len(jpeg))
            self.wfile.write(jpeg)
            self.wfile.write(b'\r\n')
        except (BrokenPipeError, ConnectionResetError):
          pass
        self.close_connection = True
      else:
        self.send_error(404)

  return Handler


def main():
  here = os.path.dirname(os.path.abspath(__file__))
  parser = argparse.ArgumentParser(
      formatter_class=argparse.ArgumentDefaultsHelpFormatter)
  parser.add_argument('-m', '--model', default=os.path.join(
      here, 'ssd_mobilenet_v2_coco_quant_postprocess_edgetpu.tflite'))
  parser.add_argument('-l', '--labels',
                      default=os.path.join(here, 'coco_labels.txt'))
  parser.add_argument('-t', '--threshold', type=float, default=0.4)
  parser.add_argument('--device', default=None,
                      help='Edge TPU to use, e.g. pci:0 or usb:0')
  parser.add_argument('--camera', default='/dev/video0')
  parser.add_argument('--media', default='/dev/media0')
  parser.add_argument('--mode', choices=sorted(SENSOR_MODES),
                      default='1280x960', help='sensor mode')
  parser.add_argument('--step', type=int, choices=(1, 2, 4), default=2,
                      help='read every step-th row and column of the capture '
                      'buffer (2: 1280x960 becomes 640x480)')
  parser.add_argument('--jpeg_quality', type=int, default=80)
  parser.add_argument('--host', default='0.0.0.0')
  parser.add_argument('--port', type=int, default=8080)
  parser.add_argument('--duration', type=float, default=0,
                      help='stop after this many seconds (0: run until Ctrl-C)')
  args = parser.parse_args()

  width, height = SENSOR_MODES[args.mode]
  setup_pipeline(args.media, width, height)
  camera = Camera(args.camera, width, height)
  shared = Shared()
  signal.signal(signal.SIGTERM, lambda *_: shared.stop.set())

  threads = [
      threading.Thread(target=capture_loop, args=(camera, args.step, shared),
                       daemon=True),
      threading.Thread(target=inference_loop, args=(args, args.step, shared),
                       daemon=True),
  ]
  server = ThreadingHTTPServer((args.host, args.port), make_handler(shared))
  server.daemon_threads = True
  threads.append(threading.Thread(target=server.serve_forever, daemon=True))
  for t in threads:
    t.start()
  print(f'Serving on http://{args.host}:{args.port}/ '
        f'(sensor {width}x{height}, stream {width // args.step}x'
        f'{height // args.step})', flush=True)

  start = time.monotonic()
  try:
    while not shared.stop.wait(5.0):
      print(json.dumps(shared.stats), flush=True)
      if args.duration and time.monotonic() - start >= args.duration:
        break
  except KeyboardInterrupt:
    pass
  shared.stop.set()
  server.shutdown()
  threads[0].join(3)
  threads[1].join(3)
  camera.close()
  if shared.error:
    raise shared.error


if __name__ == '__main__':
  main()
