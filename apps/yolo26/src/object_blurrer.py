"""Hide detected objects (people by default) in the video with a mosaic, like Ultralytics' ObjectBlurrer.

Unlike the edgetpuvision apps, which draw boxes over the video, this app changes the pixels
before the video is encoded, so the hidden objects never leave the board. It builds its own
GStreamer pipelines and uses only edgetpuvision's streaming server (as a library, unchanged):

  source -> (leaky queue) -> tee -+-> videoconvert -> I420, full size --------> appsink "full"
                                  +-> GPU scale -> RGB, model input size -----> appsink "small"
  small frame: YOLO26n on the Edge TPU -> boxes
  full frame with the same timestamp: mosaic inside the boxes -> appsrc -> x264 -> browser / file

The mosaic is applied to the very frame the boxes were detected in, so it does not lag behind
moving objects. Detection (Edge TPU) of one frame overlaps with the mosaic and hand-off of the
previous one, which a second thread does.

usage, on the board with apps/edgetpuvision deployed:
  ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/object_blurrer.py \
      main_server | main  --model PREFIX [--filter person] [--source ...] [options]
  main_server: stream to a browser (http://<board>:4664/)
  main: no display; --output FILE.mp4 writes the result, --print reports the rate
"""
import argparse
import queue
import signal
import sys
import threading
import time

import numpy as np

import gi
gi.require_version('Gst', '1.0')
gi.require_version('GstVideo', '1.0')
from gi.repository import GLib, Gst, GstVideo  # noqa: E402

from edgetpuvision import svg  # noqa: E402
from edgetpuvision.gst import parse_format  # noqa: E402
from edgetpuvision.gstreamer import make_layout  # noqa: E402
from edgetpuvision.streaming.server import StreamingServer  # noqa: E402

from yolo26 import LABELS, Detector  # noqa: E402


def make_parser():
    ap = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument('--model', required=True, help='prefix of the YOLO26n files, e.g. ~/work/yolo26/yolo26n_480')
    ap.add_argument('--source', default='/dev/video0:UYVY:1280x960:30/1',
                    help='/dev/videoN:FMT:WxH:N/D or a video file')
    ap.add_argument('--filter', default='person', help='comma-separated classes to hide ("all" for every class)')
    ap.add_argument('--threshold', type=float, default=0.1,
                    help='detection score (low: missing a person matters more than an extra mosaic)')
    ap.add_argument('--margin', type=float, default=0.05, help='box enlarged by this fraction on each side')
    ap.add_argument('--block', type=float, default=0.1,
                    help='mosaic cell size as a fraction of the shorter box side (at least 8 pixels)')
    ap.add_argument('--bitrate', type=int, default=4000000, help='H.264 bitrate (bit/s)')
    ap.add_argument('--output', help='main: write the result to this .mp4 file')
    ap.add_argument('--print', action='store_true', help='print the rate once a second and a summary at the end')
    return ap


def pixelate(plane, x1, y1, x2, y2, b):
    """Replace a rectangle of one image plane by cells of b x b pixels, each the colour of its corner."""
    r = plane[y1:y2, x1:x2]
    if r.size:
        r[:] = np.repeat(np.repeat(r[::b, ::b], b, 0), b, 1)[:r.shape[0], :r.shape[1]]


class Blurrer:
    """Two pipelines: the source into two appsinks, and an appsrc into the encoder.

    A subclass can hide the objects in another way: it overrides plan() and paint()
    (head_faces.py).
    """

    TITLE, DRAWING = 'object blurrer', 'mosaic'

    def __init__(self, args, sink, on_h264=None, on_overlay=None):
        self.args = args
        self.det = Detector(args.model)
        size = self.det.size
        labels = dict(enumerate(LABELS))
        self.allowed = None if args.filter == 'all' else \
            {i for i, n in labels.items() if n in {s.strip() for s in args.filter.split(',')}}
        self.on_h264, self.on_overlay = on_h264, on_overlay
        self.fmt = parse_format(args.source)
        live = self.fmt is not None
        if live:
            f = self.fmt
            self.frame_size = f.size
            rate = '%d/%d' % f.framerate
            src = ('v4l2src device=%s io-mode=dmabuf ! video/x-raw,format=%s,width=%d,height=%d,framerate=%s'
                   ' ! queue max-size-buffers=1 leaky=downstream' % (f.device, f.pixel, f.size.width, f.size.height, rate))
        else:
            from edgetpuvision.gstreamer import get_video_info
            info = get_video_info(args.source)
            self.frame_size = (info.get_width(), info.get_height())
            rate = '%d/%d' % (info.get_framerate_num(), info.get_framerate_denom())
            src = 'filesrc location="%s" ! decodebin' % args.source
        self.layout = make_layout((size, size), self.frame_size)
        w, h = self.frame_size
        # Frames are dropped before the tee only, so both branches see the same frames.
        self.source = Gst.parse_launch(
            src + ' ! tee name=t'
            ' t. ! queue max-size-buffers=2 ! videoconvert ! video/x-raw,format=I420'
            ' ! appsink name=full max-buffers=2 drop=false sync=false'
            ' t. ! queue max-size-buffers=1 ! glupload ! glfilterbin filter=glbox'
            ' ! video/x-raw,format=RGBA,width=%d,height=%d ! videoconvert ! video/x-raw,format=RGB'
            # a thread of its own for detection, so that the GPU scales the next frame meanwhile
            ' ! queue max-size-buffers=1 ! appsink name=small emit-signals=true max-buffers=1 drop=false sync=%s'
            % (size, size, 'false' if (live or sink != 'h264') else 'true'))
        caps = 'video/x-raw,format=I420,width=%d,height=%d,framerate=%s' % (w, h, rate)
        x264 = ('x264enc speed-preset=ultrafast tune=zerolatency threads=4 key-int-max=%d bitrate=%d aud=false'
                % (5 if sink == 'h264' else 30, args.bitrate // 1000))
        tail = {
            'h264': ' ! video/x-h264,profile=baseline ! h264parse'
                    ' ! video/x-h264,stream-format=byte-stream,alignment=nal'
                    ' ! appsink name=h264 emit-signals=true max-buffers=1 drop=false sync=false',
            'file': ' ! h264parse ! mp4mux ! filesink location="%s"' % args.output,
            'none': ' ! fakesink sync=false',
        }[sink]
        self.encoder = Gst.parse_launch('appsrc name=src is-live=%s format=time caps="%s"'
                                        ' ! queue max-size-buffers=2 ! %s%s'
                                        % ('true' if live else 'false', caps, x264, tail))
        self.appsrc = self.encoder.get_by_name('src')
        self.full = self.source.get_by_name('full')
        small = self.source.get_by_name('small')
        small.connect('new-sample', self._on_small)
        small.connect('eos', lambda _: self.work.put(None))
        if sink == 'h264':
            self.encoder.get_by_name('h264').connect('new-sample', self._on_h264)
        self.work = queue.Queue(maxsize=1)
        self.worker = threading.Thread(target=self._mosaic_loop, daemon=True)
        self.pending = None
        self.stopping = False
        self.done = threading.Event()
        self.stats = dict(frames=0, boxes=0, frames_with_boxes=0, inference=0.0, mosaic=0.0)
        self._window = [time.monotonic(), 0]
        self.info = None

    # --- pipeline control ---
    def start(self):
        self.worker.start()
        for p in (self.encoder, self.source):
            p.set_state(Gst.State.PLAYING)
            bus = p.get_bus()
            bus.add_signal_watch()
            bus.connect('message', self._on_message)

    def stop(self):
        self.stopping = True
        try:            # a streaming thread may be waiting to hand over a frame
            while True:
                self.work.get_nowait()
        except queue.Empty:
            pass
        for p in (self.source, self.encoder):
            p.set_state(Gst.State.NULL)
        try:
            self.work.put_nowait(None)
        except queue.Full:
            pass

    def request_key_frame(self):
        sink = self.encoder.get_by_name('h264')
        if sink:
            sink.send_event(GstVideo.video_event_new_upstream_force_key_unit(Gst.CLOCK_TIME_NONE, True, 0))

    def _on_message(self, bus, msg):
        if msg.type == Gst.MessageType.ERROR:
            err, dbg = msg.parse_error()
            print('GStreamer error: %s (%s)' % (err, dbg), file=sys.stderr)
            self.done.set()
        elif msg.type == Gst.MessageType.EOS and msg.src is self.encoder:
            self.done.set()

    # --- per frame ---
    def _pull_full(self, pts):
        """The full-size frame with timestamp pts (None if it was not delivered)."""
        while True:
            s = self.pending or self.full.emit('pull-sample')
            self.pending = None
            if s is None:
                return None
            p = s.get_buffer().pts
            if p == pts:
                return s
            if p > pts:
                self.pending = s
                return None

    def _on_small(self, sink):
        sample = sink.emit('pull-sample')
        if sample is None or self.stopping:
            return Gst.FlowReturn.FLUSHING
        buf = sample.get_buffer()
        ok, m = buf.map(Gst.MapFlags.READ)
        size = self.det.size
        image = np.frombuffer(m.data, np.uint8, size * size * 3).reshape(size, size, 3).copy()
        buf.unmap(m)
        full = self._pull_full(buf.pts)
        if full is None:
            return Gst.FlowReturn.OK
        t = time.perf_counter()
        d = self.det.detect(image, self.detection_threshold())
        self.stats['inference'] += time.perf_counter() - t
        if self.allowed is not None:
            d = d[[int(c) in self.allowed for c in d[:, 5]]]
        self.work.put((full, d))
        return Gst.FlowReturn.OK

    def _boxes(self, d):
        """Boxes in model-input pixels -> enlarged boxes in frame pixels (even corners, for I420)."""
        s = self.layout.size.width / self.det.size
        x0, y0 = self.layout.window[0], self.layout.window[1]
        w, h = self.frame_size
        out = []
        for x1, y1, x2, y2 in d[:, :4]:
            x1, y1, x2, y2 = x1 * s - x0, y1 * s - y0, x2 * s - x0, y2 * s - y0
            mx, my = (x2 - x1) * self.args.margin, (y2 - y1) * self.args.margin
            x1, y1 = max(int(x1 - mx) & ~1, 0), max(int(y1 - my) & ~1, 0)
            x2, y2 = min(int(x2 + mx + 1), w), min(int(y2 + my + 1), h)
            if x2 > x1 and y2 > y1:
                b = max(8, int(min(x2 - x1, y2 - y1) * self.args.block)) & ~1
                out.append((x1, y1, x2, y2, b))
        return out

    def detection_threshold(self):
        return self.args.threshold

    def plan(self, d):
        """Detections of one frame -> what paint() has to hide in it (empty: the frame stays as it is)."""
        return self._boxes(d)

    def paint(self, planes, boxes):
        """Change the Y, U and V planes of the frame."""
        for x1, y1, x2, y2, b in boxes:
            pixelate(planes[0], x1, y1, x2, y2, b)
            for p in planes[1:]:
                pixelate(p, x1 // 2, y1 // 2, (x2 + 1) // 2, (y2 + 1) // 2, b // 2)

    def _mosaic_loop(self):
        while True:
            item = self.work.get()
            if item is None:
                if not self.stopping:
                    self.appsrc.emit('end-of-stream')
                return
            sample, d = item
            if self.info is None:
                self.info = GstVideo.VideoInfo.new_from_caps(sample.get_caps())
            src = sample.get_buffer()
            t = time.perf_counter()
            boxes = self.plan(d)
            out = src           # nothing to hide: the frame goes on as it is, without a copy
            if boxes:
                ok, m = src.map(Gst.MapFlags.READ)
                data = bytearray(m.data)
                src.unmap(m)
                a = np.frombuffer(data, np.uint8)
                vi = self.info
                planes = []
                for i in range(3):
                    sw = vi.width if i == 0 else (vi.width + 1) // 2
                    sh = vi.height if i == 0 else (vi.height + 1) // 2
                    stride, off = vi.stride[i], vi.offset[i]
                    planes.append(a[off:off + stride * sh].reshape(sh, stride)[:, :sw])
                self.paint(planes, boxes)
                out = Gst.Buffer.new_wrapped(bytes(data))
                out.pts, out.duration = src.pts, src.duration
            self.stats['mosaic'] += time.perf_counter() - t
            self.appsrc.emit('push-buffer', out)
            st = self.stats
            st['frames'] += 1
            st['boxes'] += len(boxes)
            st['frames_with_boxes'] += bool(boxes)
            self._report(len(boxes))

    def _report(self, n):
        win = self._window
        win[1] += 1
        now = time.monotonic()
        if now - win[0] < 1.0:
            return
        fps = win[1] / (now - win[0])
        self._window = [now, 0]
        st = self.stats
        line = 'fps %.1f  inference %.1f ms  %s %.1f ms  hidden %d' % (
            fps, 1000 * st['inference'] / st['frames'], self.DRAWING, 1000 * st['mosaic'] / st['frames'], n)
        if self.args.print:
            print(line, flush=True)
        if self.on_overlay:
            self.on_overlay(self._overlay('YOLO26n %dx%d %s' % (self.det.size, self.det.size, self.TITLE), line))

    def _overlay(self, *lines):
        w, h = self.frame_size
        font = 0.03 * h
        doc = svg.Svg(width=w, height=h, viewBox='0 0 %d %d' % (w, h), font_size=font,
                      font_family='monospace', font_weight=500)
        for i, s in enumerate(lines):
            doc += svg.Text(s, x=20, y=20 + font + i * 1.7 * font, fill='white',
                            style='paint-order:stroke;stroke:black;stroke-width:0.2em')
        return str(doc)

    def _on_h264(self, sink):
        sample = sink.emit('pull-sample')
        buf = sample.get_buffer()
        ok, m = buf.map(Gst.MapFlags.READ)
        data = bytes(m.data)
        buf.unmap(m)
        if self.on_h264:
            self.on_h264(data)
        return Gst.FlowReturn.OK

    def summary(self):
        st = self.stats
        n = max(st['frames'], 1)
        return ('frames %d, frames with hidden objects %d, hidden boxes %d, inference %.1f ms, %s %.1f ms'
                % (st['frames'], st['frames_with_boxes'], st['boxes'], 1000 * st['inference'] / n,
                   self.DRAWING, 1000 * st['mosaic'] / n))


def init():
    """GStreamer, with a GLib main loop in the background for the bus messages."""
    Gst.init(None)
    threading.Thread(target=GLib.MainLoop().run, daemon=True).start()


def wait(done):
    stop = threading.Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    while not stop.wait(0.2) and not (done and done.is_set()):
        pass


def run(cls, args):
    """No display: --output FILE.mp4 writes the result; a video file source ends at its end."""
    init()
    b = cls(args, 'file' if args.output else 'none')
    b.start()
    wait(b.done)
    b.stop()
    print(b.summary(), flush=True)


class _Camera:
    """What StreamingServer expects of a camera: start and stop on demand, key frames."""

    def __init__(self, cls, args):
        self.cls, self.args = cls, args
        self.blurrer = None
        self.server = None
        fmt = parse_format(args.source)
        if fmt:
            self.resolution = fmt.size
        else:
            from edgetpuvision.gstreamer import get_video_info
            info = get_video_info(args.source)
            self.resolution = (info.get_width(), info.get_height())

    def start_recording(self, obj, **_):
        self.blurrer = self.cls(self.args, 'h264', on_h264=obj.write,
                                on_overlay=lambda s: self.server and self.server.send_overlay(s))
        self.blurrer.start()

    def stop_recording(self):
        if self.blurrer:
            self.blurrer.stop()
            if self.args.print:
                print(self.blurrer.summary(), flush=True)
            self.blurrer = None

    def request_key_frame(self):
        if self.blurrer:
            self.blurrer.request_key_frame()


def serve(cls, args):
    """Stream to a browser: http://<board>:4664/ (the pipelines run while a browser is connected)."""
    import logging
    logging.basicConfig(level=logging.INFO)
    init()
    camera = _Camera(cls, args)
    with StreamingServer(camera, camera.args.bitrate) as server:
        camera.server = server
        wait(None)


def main():
    run(Blurrer, make_parser().parse_args())


def main_server():
    serve(Blurrer, make_parser().parse_args())
