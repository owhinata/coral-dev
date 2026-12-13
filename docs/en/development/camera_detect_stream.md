# Camera Object Detection Streaming

A sample that runs object detection on the CSI camera (Coral Camera, OV5645) with the Edge TPU and streams the video, with the results drawn on it, to a web browser.

```
OV5645 → V4L2 (UYVY 1280x960) → copy once while downscaling (640x480)
       → SSD MobileNet V2 (Edge TPU) → draw boxes and labels → JPEG → HTTP (MJPEG)
```

With the default settings, capture, detection and streaming all run at 30 fps.

## Relation to existing samples

Coral's official [examples-camera](https://github.com/google-coral/examples-camera) has samples that run object detection on camera video.

| Sample | Output |
|---|---|
| `opencv/detect.py` | a `cv2.imshow` window |
| `gstreamer/detect.py` | a GStreamer window (SVG overlay) |

Both draw on a display attached to the board; neither streams to a browser. With this repository's setup (mainline kernel, Debian 13) the GPU and HDMI are not supported, so they cannot be used as they are. This sample follows `opencv/detect.py` for the PyCoral detection API and replaces capture and output.

## Reading the capture buffers

As described in [Porting to mainline Linux 7.3](../technical/linux_mainline_port.md), with the mainline driver as is, reading a capture buffer is about 15 times slower than ordinary memory: just copying one 1280x960 frame takes 18.8 ms. The sample keeps those reads to a minimum. With the kernel patch that makes the capture buffers cached (`kernel/patches/0020`) the copy takes 2.9 ms, but this design does no harm either way.

- **No OpenCV `VideoCapture`**: it calls V4L2 directly and treats the `mmap`ed buffers as NumPy arrays.
- **One read, only the rows needed**: with the default `--step 2` it copies every other row. That halves the amount read, and the copy takes 7.8 ms (1.0 ms with the patch). Columns are dropped afterwards, in ordinary memory.
- **The buffer goes back right after the copy**: color conversion, resizing, drawing and JPEG encoding all work on the copy. The driver does not run out of buffers when inference falls behind.
- **Capture and inference in separate threads**: the inference thread always takes the newest frame. Frames it cannot keep up with are dropped by the application.

`Camera.read()` in [camera_detect_stream.py](https://github.com/owhinata/coral-dev/blob/9ad3dc69d633a9b20b03ebe1799512b82f6fafd4/apps/camera-detect-stream/src/camera_detect_stream.py#L104-L125) is the only place that reads the buffers.

## Prerequisites

- CMake 3.16 or later
- Internet access (only for the first model download)
- The board booted with the camera-enabled kernel and device tree (`/dev/video0` is `csi capture`)
- `~/.venvs/litert` (PyCoral, OpenCV) and `v4l-utils` on the board, and the user in the `video` group (already set up in a rootfs made by `prepare-rootfs.sh`)

## Build, deploy, run

```bash
cmake -B build/camera-detect-stream -S apps/camera-detect-stream   # download the model and labels
cmake --build build/camera-detect-stream --target deploy           # copy to the board
cmake --build build/camera-detect-stream --target run              # run (Ctrl-C to stop)
```

It prints the following on start. Open `http://<board IP>:8080/` in a browser on the PC.

```
Serving on http://0.0.0.0:8080/ (sensor 1280x960, stream 640x480)
{"capture_fps": 30.0, "driver_missed_frames": 0, "buffer_copy_ms": 1.0, "processed_fps": 30.0, ...}
```

| URL | Contents |
|---|---|
| `/` | page with the video and statistics |
| `/stream` | MJPEG stream (`multipart/x-mixed-replace`) |
| `/snapshot.jpg` | the newest frame |
| `/stats` | statistics (JSON) |

!!! warning "There is no authentication"
    By default it listens on every network interface, and anyone on the same network can watch the video. Use it only on a network you trust. With `--host 127.0.0.1` it accepts connections from the board itself only.

Main options:

| Option | Default | Meaning |
|---|---|---|
| `--mode` | `1280x960` | sensor mode (`1280x960`, `1920x1080`, `2592x1944`) |
| `--step` | `2` | read every n-th row and column of the buffer (`1`, `2`, `4`) |
| `-m` / `-l` | SSD MobileNet V2 (COCO) | model and labels |
| `-t` | `0.4` | detection threshold |
| `--device` | automatic | Edge TPU to use (`pci:0`, `usb:0`, ...) |
| `--port` | `8080` | listening port |
| `--duration` | `0` | stop after this many seconds (0: no limit) |

ctest runs it for 10 seconds and checks that frames were processed.

```bash
cd build/camera-detect-stream && ctest
```

## Measurements

Coral Dev Board, sensor at 1280x960 (30 fps), built-in Edge TPU, with kernel patch `0020`. Values after running for 10 seconds; times are averages over the last 30 frames.

| `--step` | Stream size | Capture | Processing | Buffer copy | Convert and resize | Inference | Draw and JPEG |
|---|---|---|---|---|---|---|---|
| 1 | 1280x960 | 30.0 fps | 22.4 fps | 1.5 ms | 6.0 ms | 11.0 ms | 27.5 ms |
| 2 (default) | 640x480 | 30.0 fps | 30.0 fps | 1.0 ms | 4.1 ms | 11.2 ms | 8.6 ms |
| 4 | 320x240 | 30.0 fps | 30.0 fps | 0.5 ms | 6.2 ms | 12.8 ms | 4.2 ms |

- The driver lost no frames (`driver_missed_frames` was 0) with any setting.
- On a kernel without the patch the buffer copy took 16.9 ms, 7.8 ms and 4.2 ms respectively. The other values were about the same.
- Processing drops to 22.4 fps with `--step 1` because JPEG encoding at 1280x960 takes long. Capture stays at 30 fps.
- With the default settings, streaming stayed at 30 fps with three simultaneous clients (181 frames in 6 seconds).

The 1920x1080 and 2592x1944 modes were not measured.
