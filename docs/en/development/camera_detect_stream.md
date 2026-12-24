# Camera Object Detection Streaming

This sample runs object detection on video from the CSI camera (Coral Camera, OV5645) with the Edge TPU, and streams the video with the detection results overlaid to a web browser.

```
OV5645 → V4L2 (UYVY 1280x960) → copy once while downscaling (640x480)
       → SSD MobileNet V2 (Edge TPU) → draw bounding boxes and labels → JPEG → HTTP (MJPEG)
```

With the default settings, capture, detection and streaming all run at 30 fps ([Measurements](#results)).

## Relation to existing samples

Coral's official [examples-camera](https://github.com/google-coral/examples-camera) has samples that run object detection on camera video.

| Sample | Output |
|---|---|
| `opencv/detect.py` | a `cv2.imshow` window |
| `gstreamer/detect.py` | a GStreamer window (SVG overlay) |

Both show the video on a display connected to the board. Neither can stream to a browser. When this sample was written, this repository's setup (mainline kernel, Debian 13) did not support the GPU or HDMI, so neither sample could be used as it was. The GPU and HDMI work now ([Porting to mainline Linux 7.3](../technical/linux_mainline_port.md)), but the official samples have not been tested on this setup. This sample uses the PyCoral detection API in the same way as `opencv/detect.py`, with new code for capture and streaming.

## Reading the capture buffers

As described in [Porting to mainline Linux 7.3](../technical/linux_mainline_port.md), with the unmodified mainline driver, reading a capture buffer is about 15 times slower than reading ordinary memory. In the measurement, copying one 1280 × 960 frame took 18.8 ms. This sample reduces the amount it reads as follows. With the kernel patch that makes the capture buffers cached (`kernel/patches/0020`), the same copy took 2.9 ms. This implementation also works unchanged on a kernel with the patch.

- **No OpenCV `VideoCapture`**: it calls the V4L2 API directly and treats the buffers mapped with `mmap` as NumPy arrays.
- **One read, only the rows needed**: with the default `--step 2`, it copies every other row. This halves the amount read, and the copy took 7.8 ms in the measurement (1.0 ms with the patch). Columns are dropped afterwards, in the ordinary memory of the copy.
- **The buffer is returned to the driver right after the copy**: color conversion, downscaling, drawing and JPEG encoding all work on the copied data. The driver does not run out of buffers when inference falls behind.
- **Capture and inference run in separate threads**: the inference thread always processes only the newest frame. When several frames arrive while the inference thread is processing one frame, every frame except the last is overwritten by the next frame and is not processed.

`Camera.read()` in [camera_detect_stream.py](https://github.com/owhinata/coral-dev/blob/9ad3dc69d633a9b20b03ebe1799512b82f6fafd4/apps/camera-detect-stream/src/camera_detect_stream.py#L104-L125) is the only place that reads the buffers.

## Prerequisites

- Docker usable on the PC. CMake and Ninja are in the container (see [App Build Environment](../setup/getting_started.md#cross-compiler))
- Internet access (used the first time, when the model and the label file are downloaded and when the Docker image is created)
- The board booted with a kernel and device tree that support the camera (`/dev/video0` is `csi capture`)
- `~/.litert` (PyCoral, OpenCV) and `v4l-utils` on the board, and the user in the `video` group (already set up in a rootfs created by `rootfs/build.sh` or by the earlier `prepare-rootfs.sh`)

## Build, deploy, run

```bash
source apps/coral.sh                                                              # once per shell
coral cmake -G Ninja -S apps/camera-detect-stream -B build/camera-detect-stream   # download the model and labels
coral cmake --build build/camera-detect-stream --target deploy                    # transfer to the board
coral cmake --build build/camera-detect-stream --target run                       # run (Ctrl-C to stop)
```

On start, it prints the following. Open `http://<board IP>:8080/` in a browser on the PC.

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
    By default, it listens on all IPv4 addresses of the board (`0.0.0.0`). Anyone on a network that can reach the board can watch the video, so use it only on a network you trust. With `--host 127.0.0.1`, it accepts connections only from the board itself.

Main options:

| Option | Default | Meaning |
|---|---|---|
| `--mode` | `1280x960` | sensor mode (`1280x960`, `1920x1080`, `2592x1944`) |
| `--step` | `2` | interval of the rows and columns read from the buffer (`1`, `2`, `4`) |
| `-m` / `-l` | SSD MobileNet V2 (COCO) | model and labels |
| `-t` | `0.4` | confidence threshold |
| `--device` | automatic | Edge TPU to use (`pci:0`, `usb:0`, ...) |
| `--port` | `8080` | listening port |
| `--duration` | `0` | exit after this many seconds (0: no limit) |

ctest transfers the files to the board, runs the application for 10 seconds, and checks that frames were processed and that the exit status of the application is 0.

```bash
coral ctest --test-dir build/camera-detect-stream
```

## Measurements { #results }

Measurement conditions: Coral Dev Board, sensor mode 1280 × 960 (30 fps), built-in Edge TPU, with kernel patch `0020`. The values are from a 10-second run of the application, and the times are averages over the last 30 frames. "Detection" is the sum of inference on the Edge TPU (`interpreter.invoke()`) and post-processing (`detect.get_objects()`).

| `--step` | Stream size | Capture | Processing | Buffer copy | Color conversion and downscaling | Detection | Drawing and JPEG encoding |
|---|---|---|---|---|---|---|---|
| 1 | 1280 × 960 | 30.0 fps | 22.4 fps | 1.5 ms | 6.0 ms | 11.0 ms | 27.5 ms |
| 2 (default) | 640 × 480 | 30.0 fps | 30.0 fps | 1.0 ms | 4.1 ms | 11.2 ms | 8.6 ms |
| 4 | 320 × 240 | 30.0 fps | 30.0 fps | 0.5 ms | 6.2 ms | 12.8 ms | 4.2 ms |

- The driver dropped no frames (`driver_missed_frames` was 0) with any setting.
- On a kernel without the patch, the buffer copy took 16.9 ms, 7.8 ms and 4.2 ms, in the order of the rows of the table. The other values were about the same.
- The processing frame rate dropped to 22.4 fps with `--step 1` because JPEG encoding at 1280 × 960 takes a long time. Capture stayed at 30 fps.
- With the default settings, streaming stayed at 30 fps with three simultaneous clients (181 frames in 6 seconds).

The 1920 × 1080 and 2592 × 1944 modes were not measured.
