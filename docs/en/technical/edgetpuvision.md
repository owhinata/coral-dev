# Notes on edgetpuvision

`edgetpuvision` is Coral's official Python package for cameras, shipped with Mendel Linux. It classifies or detects objects in camera or video frames on the Edge TPU and either shows the result on a display or streams it to a browser. It was examined while writing the [camera object detection streaming](../development/camera_detect_stream.md) sample, to see whether it could be reused.

In short: it depends heavily on GStreamer and the GPU (OpenGL ES), and does not run as it is with this repository's setup (mainline kernel, Debian 13). Now that the GPU and HDMI work, it has been patched to run; see [edgetpuvision](../development/edgetpuvision.md) for how to use it.

!!! note "What was examined"
    These notes come from reading the source of the copy in the Mendel rootfs taken from the pre-migration eMMC backup (Debian package `python3-edgetpuvision` 8-1, Python package version 7.0). The "Layout", "How it works" and "Comparison" sections describe this original implementation, which was not run on Mendel. The upstream repository is [coral.googlesource.com/edgetpuvision](https://coral.googlesource.com/edgetpuvision); its commit `d17d7fdf` (2021-10-04) has the same contents as the Mendel copy (it is not under `google-coral` on GitHub). The license is Apache 2.0.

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

## Why it does not run as it is with this repository's setup

When these notes were written the GPU and HDMI were not supported. Both work now ([Porting to mainline Linux 7.3](linux_mainline_port.md)), and it was ported by addressing the points below. The list of changes is in [edgetpuvision](../development/edgetpuvision.md).

- **OpenGL ES 3 is required**: `glsvgoverlaysink` uses ES 3 features such as vertex array objects. etnaviv (GC7000) only goes up to ES 2.0. It also depends on PyGObject internals, such as rewriting a query's reference count, and fails with the current PyGObject. The display now uses GStreamer's own `overlaycomposition` and `glimagesink`.
- **No RGB read-back**: the inference branch reads the GPU texture back as RGB. etnaviv can only read back RGBA, so the frame is read as RGBA and `videoconvert` drops the alpha channel.
- **Dependencies are not installed**: it needs GStreamer (`gstreamer1.0-gl`, `-plugins-good` / `-bad` / `-ugly`, `python3-gst-1.0`, the Python plugin loader), `python3-gi`, `python3-opengl`, `python3-cairo`, `gir1.2-gtk-3.0` and `gir1.2-rsvg-2.0`. They were added to `prepare-rootfs.sh`. These are packages for the system `python3`, so the PyCoral venv uses them by appending the system package path.
- **Different camera formats**: the default `--source` is YUY2 at 640x480 or 1280x720. The mainline ov5645 driver delivers UYVY in only three sizes: 1280x960, 1920x1080 and 2592x1944. The format also has to be set on every entity with `media-ctl` before capturing.
- **API changes**: it uses APIs that are gone in GStreamer 1.26 and Python 3.13, such as `GstVideo.VideoInfo.from_caps()` and `collections.Sequence`. The generated Protocol Buffers file cannot be loaded by the current protobuf either.

The PyCoral API (`pycoral.adapters`, `pycoral.utils.edgetpu`) works unchanged with 2.0.3.

### What it took to reach 30 fps {#30-fps}

The camera delivers 30 fps and the detection model runs in 11-12 ms, but right after the port the stream ran at about 15 fps and detection at about 22 fps. There were two causes, fixed as follows.

**Streaming: reading the capture buffers was slow.** Inference and the display avoid the problem: with `io-mode=dmabuf` on `v4l2src`, `glupload` imports the buffers straight into the GPU and the CPU never reads the full-resolution frames. Streaming alone uses `videoconvert ! x264enc`, as in the original code, so the CPU reads the capture buffers. These were [uncached memory](linux_mainline_port.md), and converting UYVY to I420 took 41 ms per frame (x264 itself encodes 1280x960 at 30 fps). With the capture buffers changed to cached memory in the kernel (`kernel/patches/0020`), the same conversion takes 3.9 ms and the stream runs at 30 fps.

| Path (1280x960) | Without the patch | With the patch |
|---|---|---|
| Capture only | 30 fps | 30 fps |
| Capture + `videoconvert` (UYVY → I420) | 24 fps (41 ms/frame) | 30 fps (3.9 ms/frame) |
| Capture + `videoconvert` + `x264enc` | 15 fps | 30 fps |

Two ways of avoiding the kernel change were tried; neither reached 30 fps.

- Colour conversion on the GPU, read back as RGBA: the 1280x960 read-back cannot keep up, and the stream dropped to 8 fps and detection to 16 fps.
- `videoconvert n-threads=4`: stream 24 fps, detection 20 fps, at about 280 % CPU.

**Detection: the inference callback held up the GPU work.** In the original pipeline, `glbox` (scaling on the GPU) and the appsink callback (inference, reading the results, building the SVG) run one after the other in the same thread. For detection the GPU side takes about 16 ms and the callback about 33 ms: about 50 ms in total, or roughly 20 fps. A `queue` in front of the appsink gives the callback a thread of its own, the two overlap, and detection runs at 30 fps.

A `queue` alone makes the app hang on exit, though. When the Python callback releases a GL buffer it waits for the GL thread, while the GL thread waits for the Python lock (GIL) to run `glbox`, which is written in Python. A `videoconvert` in front of the `queue` therefore does the read-back from the GPU and the RGBA → RGB conversion in a C element, and the callback only ever sees ordinary memory.

```
... ! glfilterbin filter=glbox ! video/x-raw,format=RGBA ! videoconvert ! video/x-raw,format=RGB
    ! queue max-size-buffers=1 leaky=downstream ! appsink
```

**Display: waiting for the GPU.** On HDMI, classification ran at 30 fps, but detection put only about 27 frames a second on the screen (inference 28-30 fps). All GL elements of GStreamer run on one GL thread. That thread spent about 75 % of its time waiting for the GPU (etnaviv `WAIT_FENCE` and `GEM_CPU_PREP`) and was idle for only 1.5 %.

- **Frames skipped by QoS**: frames reached the display sink 12-42 ms after their deadline, and the GL elements upstream dropped frames in response to the sink's QoS events. The sink now has `qos` off and `max-lateness` -1, so late frames are shown too.
- **Duplicate colour conversion**: the display branch and the inference branch each converted UYVY to RGBA (1280x960). The conversion now happens once, in front of the `tee`.
- **Overlay upload**: every update of the image with the boxes is uploaded to the GPU as a new texture, and the GL thread waits for the GPU each time. With the overlay frozen the display ran at 30 fps, with an update per frame at 28.5 fps. The overlay is now redrawn at most 15 times a second, and only the area that holds content is uploaded. The boxes lag by one frame (33 ms) at most.

| `detect` (1280x960, HDMI 1920x1080) | Before | After |
|---|---|---|
| Full screen: display / inference | 26.7 fps / about 29 fps | 29.8-30.0 fps / about 29 fps |
| Window: display / inference | 27.1 fps / 30 fps | 30 fps / 30 fps |

The display frame rate comes from the times at which the display sink rendered frames (`GST_DEBUG=basesink:5` log), without the first 3 seconds. Full-screen detection still leaves the GL thread no headroom, so inference stays slightly below 30 fps. Uploading the overlay as separate tiles with content was also tried: every rectangle costs a wait for the GPU, and the display dropped to 15 fps.

## Ideas worth borrowing

- **Overlay in the browser**: nothing is drawn into the video, so the board does not pay for drawing and re-encoding. In camera-detect-stream, JPEG encoding at 1280x960 takes about 25 ms and is the bottleneck.
- **H.264 transport**: it needs about one ninth of the bandwidth of JPEG. The i.MX 8M Quad has no hardware H.264 encoder, though, so this means software encoding with x264. The CPU load was not measured.
- **Only the inference image reaches the CPU**: where the GPU works, the CPU never has to read the full-resolution frames.
