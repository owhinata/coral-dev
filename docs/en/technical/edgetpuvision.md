# Notes on edgetpuvision

`edgetpuvision` is Coral's official Python package for cameras, shipped with Mendel Linux. It runs classification or detection on camera or video frames with the Edge TPU, and either shows the results on a display or streams them to a browser. It was examined while writing the [camera object detection streaming](../development/camera_detect_stream.md) sample, to see whether it could be reused.

In conclusion, `edgetpuvision` depends heavily on GStreamer and the GPU (OpenGL ES), and does not run unmodified on this repository's setup (mainline kernel, Debian 13). The GPU and HDMI started working later, so the package was patched to run on this setup. For usage, see [edgetpuvision](../development/edgetpuvision.md).

!!! note "What was examined"
    This page is the result of reading the source of the package in the Mendel rootfs, which was extracted from the pre-migration eMMC backup (Debian package `python3-edgetpuvision` 8-1, Python package version 7.0). The "Layout", "How it works" and "Comparison" sections describe this original implementation. The original implementation was not run on Mendel. The upstream repository is [coral.googlesource.com/edgetpuvision](https://coral.googlesource.com/edgetpuvision). Its commit `d17d7fdf` (2021-10-04) has the same contents as the Mendel package. The repository is not under `google-coral` on GitHub. The license is Apache 2.0.

## Layout

| Location | Contents |
|---|---|
| `/usr/bin/edgetpu_detect`, `edgetpu_classify` | show the results on a display connected to the board |
| `/usr/bin/edgetpu_detect_server`, `edgetpu_classify_server` | stream the results to a browser |
| `/usr/bin/edgetpu_demo` | demo that uses a bundled video (`--device` for the display, `--stream` for streaming) |
| `/usr/lib/python3/dist-packages/edgetpuvision/` | the package itself (about 2100 lines): GStreamer pipeline construction, inference, SVG generation, streaming server |
| `/usr/lib/aarch64-linux-gnu/gstreamer-1.0/python/` | three GStreamer elements implemented in Python (`glbox`, `glsvgoverlaysink`, `glsvgoverlaysrc`, about 1300 lines in total) |

The input is specified with `--source`. A camera is specified in the form `/dev/video0:YUY2:640x480:30/1` (device, pixel format, resolution, frame rate). mp4 files and image files can also be specified. Inference uses the PyCoral API (`edgetpu.make_interpreter`, `edgetpu.run_inference`, `detect.get_objects`). When several comma-separated models are passed to `--model`, the model can be switched while the application is running.

## How it works

The whole processing is implemented as a GStreamer pipeline. A `tee` splits the camera input into two branches: one for inference, and the other for display or streaming.

### Inference branch

```
v4l2src → glupload → glfilterbin filter=glbox → video/x-raw,format=RGB,<model input size> → appsink
```

- Downscaling and conversion to RGB run on the GPU. `glbox` is a Python element derived from `GstGL.GLFilter`. It runs a shader through PyOpenGL (GLES3).
- The Python code receives only an RGB image of the model's input size. The `appsink` is set to `max-buffers=1` and `drop=true`. It holds one frame, and when a new frame arrives before inference has taken that frame, the `appsink` drops the old frame it holds.

### On-screen display (`edgetpu_detect`)

- Detection results are converted to an SVG string (`svg.py`, `overlay()` in `detect.py`).
- `glsvgoverlaysink` renders the SVG with librsvg and cairo, and overlays it on the video on the GPU. It uses DMABUF buffers.

### Browser streaming (`edgetpu_detect_server`)

```
v4l2src → videoconvert → x264enc (ultrafast, zerolatency, key-int-max=5) → h264parse → appsink
```

- The video is encoded to H.264 (baseline) with the x264 software encoder. The default bitrate is 1 Mbit/s (`--bitrate`). When the input is an mp4 file, the H.264 stream in the file is sent as it is, without re-encoding.
- The streaming server is the package's own implementation. It listens on port 4664 for the web, and also on TCP ports 4665 and 4666.
- The server sends H.264 NAL units and SVG to the browser as Protocol Buffers messages over a WebSocket (`/stream`).
- The browser plays the video with a JavaScript H.264 decoder (Broadway) and overlays the SVG on it. Nothing is drawn into the video itself.

## Comparison with camera-detect-stream

| Item | edgetpuvision | camera-detect-stream |
|---|---|---|
| Downscaling, color conversion | GPU (GLES3 shader) | CPU (copy while skipping rows) |
| Video compression | H.264 (x264, 1 Mbit/s by default) | JPEG (about 9 Mbit/s measured at 640 × 480, 30 fps) |
| Transport | WebSocket + JavaScript decoder | HTTP `multipart/x-mixed-replace` |
| Overlay | SVG overlaid on the video in the browser | drawn into the video on the board |
| Dependencies | GStreamer, PyGObject, PyOpenGL, cairo, librsvg, protobuf, Weston | OpenCV, v4l-utils |
| Code size | about 3500 lines plus JavaScript | about 420 lines |

## Why it does not run as it is with this repository's setup

When this investigation was made, this repository's setup did not support the GPU or HDMI. Both started working later ([Porting to mainline Linux 7.3](linux_mainline_port.md)). `edgetpuvision` was then ported with the changes below. The list of changes is in [edgetpuvision](../development/edgetpuvision.md).

- **OpenGL ES 3 is required**: `glsvgoverlaysink` uses ES 3 features such as vertex array objects. etnaviv (GC7000) supports only up to ES 2.0. `glsvgoverlaysink` also depends on PyGObject internals, for example by directly rewriting the reference count of a query. For this reason, it does not work with the current PyGObject. The display was replaced with GStreamer's standard `overlaycomposition` and `glimagesink`.
- **RGB read-back is not available**: the inference branch reads the GPU texture back as RGB. etnaviv can read back only RGBA. The port therefore reads the frame back as RGBA, and `videoconvert` removes the alpha channel.
- **Dependencies are not installed**: it needs the GStreamer packages (`gstreamer1.0-gl`, `-plugins-good` / `-bad` / `-ugly`, `python3-gst-1.0`, the Python plugin loader), `python3-gi`, `python3-opengl`, `python3-cairo`, `gir1.2-gtk-3.0` and `gir1.2-rsvg-2.0`. These packages are in the package list of the rootfs (`rootfs/packages`). They are packages for the system `python3`. The PyCoral venv uses them by appending the system package path to the end of the module search path.
- **The camera format differs**: the default `--source` is YUY2 at 640 × 480 or 1280 × 720. The mainline ov5645 driver outputs UYVY, at only three resolutions: 1280 × 960, 1920 × 1080 and 2592 × 1944. In addition, the format must be set on each entity with `media-ctl` before capture.
- **API changes**: it uses APIs that are no longer available in GStreamer 1.26 and Python 3.13, such as `GstVideo.VideoInfo.from_caps()` and `collections.Sequence`. The generated Protocol Buffers file also cannot be loaded by the current protobuf.

The PyCoral API (`pycoral.adapters`, `pycoral.utils.edgetpu`) worked unchanged with 2.0.3.

### Changes needed to reach 30 fps {#30-fps}

The camera frame rate is 30 fps, and the inference time of the detection model was 11-12 ms in the measurement. However, right after the port, streaming ran at about 15 fps and detection inference at about 22 fps. In this section, the "inference" frame rate is the number of frames per second on which inference ran. There were two causes, and each was fixed as follows.

**Streaming: reading the capture buffers was slow.** `v4l2src` is set to `io-mode=dmabuf`. In the inference and display branches, `glupload` imports the buffers directly into the GPU, so the CPU does not read the full-resolution frames. Only the streaming branch uses `videoconvert ! x264enc`, as in the original code, and there the CPU reads the capture buffers. These buffers were [uncached memory](linux_mainline_port.md), so in the measurement, converting UYVY to I420 took 41 ms per frame (x264 encoding itself sustained 30 fps at 1280 × 960). After the kernel was changed to make the capture buffers cached memory (`kernel/patches/0020`), the same conversion took 3.9 ms and streaming ran at 30 fps.

| Path (1280 × 960) | Without the patch | With the patch |
|---|---|---|
| Capture only | 30 fps | 30 fps |
| Capture + `videoconvert` (UYVY → I420) | 24 fps (41 ms/frame) | 30 fps (3.9 ms/frame) |
| Capture + `videoconvert` + `x264enc` | 15 fps | 30 fps |

The following methods, which do not change the kernel, were also tried, but neither reached 30 fps.

- Color conversion on the GPU, read back as RGBA: the 1280 × 960 read-back could not sustain 30 fps. Streaming dropped to 8 fps and detection inference to 16 fps.
- `videoconvert n-threads=4`: streaming ran at 24 fps and detection inference at 20 fps, with about 280 % CPU usage.

**Detection: the inference callback blocked the GPU processing.** In the original pipeline, one thread runs `glbox` (downscaling on the GPU) and the appsink callback (inference, getting the detection results, generating the SVG) in sequence. In the measurement for detection, the GPU side took about 16 ms and the callback about 33 ms. The total was about 50 ms, and detection inference ran at around 20 fps. With a `queue` added in front of the appsink so that the callback runs in a separate thread, the two ran in parallel and detection inference reached 30 fps.

However, with only the `queue` added, the application hangs on exit. When the Python callback releases a GL buffer, it waits for the GL thread. The GL thread in turn waits for the Python lock (GIL) to run `glbox`, which is implemented in Python, so the two deadlock. A `videoconvert` was therefore placed in front of the `queue`. An element implemented in C does the read-back from the GPU and the RGBA → RGB conversion, and the callback receives only ordinary memory.

```
... ! glfilterbin filter=glbox ! video/x-raw,format=RGBA ! videoconvert ! video/x-raw,format=RGB
    ! queue max-size-buffers=1 leaky=downstream ! appsink
```

**Display: time spent waiting for the GPU.** On HDMI, classification ran at 30 fps, but with detection, the frames rendered on the screen were at about 27 fps (inference ran at 28-30 fps). All GL elements of GStreamer run on one GL thread. In the measurement, this thread spent about 75 % of its time waiting for the GPU (etnaviv `WAIT_FENCE` and `GEM_CPU_PREP`) and was idle only 1.5 % of the time.

- **Frames dropped by QoS**: frames reached the display sink 12-42 ms after their deadline. In response to the QoS events sent by the sink, the upstream GL elements dropped frames. The sink now has `qos` disabled and `max-lateness` set to -1, so that late frames are displayed too.
- **Duplicate color conversion**: the display branch and the inference branch each converted UYVY to RGBA (1280 × 960). The conversion is now done only once, in front of the `tee`.
- **Overlay upload**: the image with the bounding boxes is uploaded to the GPU as a new texture on every update. The GL thread waits for the GPU each time. In the measurement, the display ran at 30 fps with the overlay updates stopped, and at 28.5 fps with an update on every frame. Updates are now limited to 15 per second, and only the area that contains content is cropped and uploaded. The update of the boxes is delayed by at most one frame (33 ms).

| `detect` (1280 × 960, HDMI 1920 × 1080) | Before | After |
|---|---|---|
| Full screen: display / inference | 26.7 fps / about 29 fps | 29.8-30.0 fps / about 29 fps |
| Window: display / inference | 27.1 fps / 30 fps | 30 fps / 30 fps |

The display frame rate was calculated from the times at which the display sink rendered frames (`GST_DEBUG=basesink:5` log), excluding the first 3 seconds after startup. In full-screen detection, the GL thread still had no headroom after the changes, and inference stayed slightly below 30 fps. Uploading the overlay as separate tiles that contain content was also tried. With this method, each rectangle caused a wait for the GPU, and the display dropped to 15 fps.

## Ideas worth borrowing

- **Overlay in the browser**: the board draws nothing into the video, so it has no drawing or re-encoding load. In the measurement of camera-detect-stream, JPEG encoding at 1280 × 960 took about 25 ms and was the bottleneck.
- **Send H.264**: it needs about one ninth of the bandwidth of JPEG. However, the i.MX 8M Quad has no hardware H.264 encoder, so the video is encoded in software with x264. When this investigation was made, the CPU load had not been measured. The CPU usage measured after the port is in [edgetpuvision](../development/edgetpuvision.md).
- **Only the inference image is passed to the CPU**: where the GPU is available, the CPU does not need to read the full-resolution frames.
