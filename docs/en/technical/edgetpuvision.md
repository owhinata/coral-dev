# Notes on edgetpuvision

`edgetpuvision` is Coral's official Python package for cameras, shipped with Mendel Linux. It classifies or detects objects in camera or video frames on the Edge TPU and either shows the result on a display or streams it to a browser. It was examined while writing the [camera object detection streaming](../development/camera_detect_stream.md) sample, to see whether it could be reused.

In short: it depends heavily on GStreamer and the GPU (OpenGL ES), and does not run as it is with this repository's setup (mainline kernel, Debian 13).

!!! note "What was examined"
    These notes come from reading the source of the copy in the Mendel rootfs taken from the pre-migration eMMC backup (Debian package `python3-edgetpuvision` 8-1, Python package version 7.0). It was not run. The upstream repository was not checked (the package's `copyright` gives `https://coral.ai` as Source; it is not under `google-coral` on GitHub). The license is Apache 2.0.

## Layout

| Location | Contents |
|---|---|
| `/usr/bin/edgetpu_detect`, `edgetpu_classify` | show results on a display attached to the board |
| `/usr/bin/edgetpu_detect_server`, `edgetpu_classify_server` | stream results to a browser |
| `/usr/bin/edgetpu_demo` | demo with a bundled video (`--device` for the display, `--stream` for streaming) |
| `/usr/lib/python3/dist-packages/edgetpuvision/` | the package (about 2100 lines): GStreamer pipeline construction, inference, SVG generation, streaming server |
| `/usr/lib/aarch64-linux-gnu/gstreamer-1.0/python/` | three GStreamer elements written in Python (`glbox`, `glsvgoverlaysink`, `glsvgoverlaysrc`, about 1300 lines) |

The input is given with `--source`. A camera is written as `/dev/video0:YUY2:640x480:30/1` (device, pixel format, size, frame rate); mp4 and image files also work. Inference goes through PyCoral (`edgetpu.make_interpreter`, `edgetpu.run_inference`, `detect.get_objects`). Several comma-separated models can be passed to `--model` and switched while running.

## How it works

Everything is a GStreamer pipeline. A `tee` splits the camera input in two: one branch for inference, the other for display or streaming.

### Inference branch

```
v4l2src → glupload → glfilterbin filter=glbox → video/x-raw,format=RGB,<model input size> → appsink
```

- Scaling and conversion to RGB run on the GPU. `glbox` is a Python element derived from `GstGL.GLFilter` that runs a shader through PyOpenGL (GLES3).
- Python only receives an RGB image of the model's input size. The `appsink` has `max-buffers=1` and `drop=true`, so frames that inference cannot keep up with are dropped.

### On-screen display (`edgetpu_detect`)

- Detection results become an SVG string (`svg.py`, `overlay()` in `detect.py`).
- `glsvgoverlaysink` renders the SVG with librsvg and cairo and composites it over the video on the GPU, using DMABUF buffers.

### Browser streaming (`edgetpu_detect_server`)

```
v4l2src → videoconvert → x264enc (ultrafast, zerolatency, key-int-max=5) → h264parse → appsink
```

- The video is encoded to H.264 (baseline) in software with x264. The default bitrate is 1 Mbps (`--bitrate`). With an mp4 input the H.264 from the file is sent without re-encoding.
- The streaming server is its own implementation. It listens on port 4664 for the web, plus TCP ports 4665 and 4666.
- The browser receives H.264 NAL units and SVG as Protocol Buffers messages over a WebSocket (`/stream`).
- The browser plays the video with a JavaScript H.264 decoder (Broadway) and lays the SVG over it. Nothing is drawn into the video itself.

## Comparison with camera-detect-stream

| Item | edgetpuvision | camera-detect-stream |
|---|---|---|
| Scaling, color conversion | GPU (GLES3 shader) | CPU (copy while skipping rows) |
| Video compression | H.264 (x264, 1 Mbps by default) | JPEG (about 9 Mbps measured at 640x480, 30 fps) |
| Transport | WebSocket + JavaScript decoder | HTTP `multipart/x-mixed-replace` |
| Overlay | SVG laid over the video in the browser | drawn into the video on the board |
| Dependencies | GStreamer, PyGObject, PyOpenGL, cairo, librsvg, protobuf, Weston | OpenCV, v4l-utils |
| Code size | about 3500 lines plus JavaScript | about 420 lines |

## Why it does not run with this repository's setup

- **No GPU support**: the mainline port has no working GPU or HDMI ([Porting to mainline Linux 7.3](linux_mainline_port.md)). The inference branch is built on `glupload` and `glbox`, so the GPU is needed even for streaming only.
- **Dependencies are not installed**: `python3-edgetpuvision` depends on GStreamer (`gstreamer1.0-gl`, `-plugins-good` / `-bad` / `-ugly`, `python3-gst-1.0`, the Python plugin loader), `python3-gi`, `python3-opengl`, `python3-cairo`, `python3-protobuf` and `weston`. None of them are in the current rootfs.
- **Different camera formats**: the default `--source` is YUY2 at 640x480 or 1280x720. The mainline ov5645 driver delivers UYVY in only three sizes: 1280x960, 1920x1080 and 2592x1944. The format also has to be set on every stage with `media-ctl` before capturing.
- **PyCoral version**: it requires `pycoral>=1.0.0`. The API still exists in PyCoral 2.0.3, but this was not tested.

A port would replace `glupload` and `glbox` with the software `videoconvert` and `videoscale`. The [slow reads from the capture buffers](linux_mainline_port.md) should then apply inside GStreamer in the same way; this was not tried.

## Ideas worth borrowing

- **Overlay in the browser**: nothing is drawn into the video, so the board does not pay for drawing and re-encoding. In camera-detect-stream, JPEG encoding at 1280x960 takes about 25 ms and is the bottleneck.
- **H.264 transport**: it needs about one ninth of the bandwidth of JPEG. The i.MX 8M Quad has no hardware H.264 encoder, though, so this means software encoding with x264. The CPU load was not measured.
- **Only the inference image reaches the CPU**: where the GPU works, the CPU never has to read the full-resolution frames.
