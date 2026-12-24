# edgetpuvision

This app is a port of Coral's official camera package, [edgetpuvision](https://coral.googlesource.com/edgetpuvision), to this repository's setup (mainline kernel, Debian 13, Weston). It runs classification or object detection on video from the CSI camera (OV5645) with the Edge TPU, and either shows the results on the HDMI display or streams them to a web browser.

```
OV5645 → v4l2src (UYVY 1280x960, DMABUF) → glupload ─┬→ overlaycomposition → glimagesink (display)
                                                      └→ glbox (GPU downscaling) → appsink → Edge TPU → SVG
```

Downscaling and color conversion run on the GPU (etnaviv). Only an image downscaled to the model's input size is passed to the CPU. See [Notes on edgetpuvision](../technical/edgetpuvision.md) for details of how it works.

| App | Output | Measurements (camera resolution 1280 × 960) |
|---|---|---|
| `detect` | HDMI (Weston) | display 30 fps, inference 30 fps (inference about 29 fps in full screen) |
| `classify` | HDMI (Weston) | display 30 fps, inference 30 fps |
| `detect_server` | browser (`http://<board IP>:4664/`) | streaming 30 fps, inference 30 fps, CPU usage about 210 % |
| `classify_server` | browser | streaming 30 fps, inference 30 fps, CPU usage about 175 % |

In the table, "inference" is the number of frames per second on which inference ran. The CPU usage values in the table were recorded when the default streaming bitrate was 1000000 bit/s, the same as upstream. The CPU usage of the whole application with the current default (4000000 bit/s) has not been measured.

The i.MX 8M Quad has no hardware H.264 encoder, so streaming encodes the 1280 × 960 video in software with x264. Streaming at 30 fps requires the kernel patch that makes the capture buffers cached memory (`kernel/patches/0020`). In the measurement, streaming on a kernel without this patch was about 15 fps ([why](../technical/edgetpuvision.md#30-fps)).

## Layout

The upstream source is not kept in this repository. The build fetches a pinned commit and applies the patch. The part that is transferred to the board (`edgetpuvision/`, `plugins/python/`, `LICENSE`) is also unpacked into `apps/edgetpuvision/src/`. As a result, `src/` has the same layout as `~/work/edgetpuvision/` on the board, and you can read the patched code in `src/` (`.gitignore` excludes the unpacked files). When a patch changes or `src/edgetpuvision/` is deleted, the build unpacks the files again, and any edits made to the unpacked files are lost. To change the code, add a patch.

| File | Contents |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/edgetpuvision/CMakeLists.txt) | Fetches upstream (commit `d17d7fdf`), applies the patch, downloads the models, deploys |
| [patches/0001-port-to-debian-13.patch](https://github.com/owhinata/coral-dev/blob/d6354ce67feb39260927f28718fc88ecf896fa3a/apps/edgetpuvision/patches/0001-port-to-debian-13.patch) | The changes made for the port |
| [src/edgetpuvision.sh](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/edgetpuvision/src/edgetpuvision.sh) | Launcher script that runs on the board. Sets up the camera (`media-ctl`) and the environment variables |
| [src/run_app.py](https://github.com/owhinata/coral-dev/blob/399bfef8cb8936cc7d7f2db3483ba89fb54c9f8d/apps/edgetpuvision/src/run_app.py) | Starts an app with the Python of the PyCoral venv, with the system GStreamer (`gi`) and other system packages also importable. It can also start apps kept outside edgetpuvision |
| [src/setup-board.sh](https://github.com/owhinata/coral-dev/blob/51b0e2bd60ea97fd5b5236f92651820162358fe0/apps/edgetpuvision/src/setup-board.sh) | Installs the required packages on the board |

## Prerequisites

- Docker usable on the PC (CMake, Ninja and git are in the container; see [App Build Environment](../setup/getting_started.md#cross-compiler)), and internet access (for the first fetch and the model download)
- The board booted with a kernel that supports the GPU, HDMI and the camera, and Weston running ([Porting to mainline Linux 7.3](../technical/linux_mainline_port.md)). Even when only streaming to a browser is used, downscaling on the GPU uses Weston's display
- `~/.litert` (PyCoral) on the board
- GStreamer and related packages installed on the board. A rootfs created by `rootfs/build.sh` or by the earlier `prepare-rootfs.sh` already has them. On a rootfs created before these packages were added to `prepare-rootfs.sh`, run the following commands once after deploying:

    ```bash
    mdt shell
    sudo bash ~/work/edgetpuvision/setup-board.sh
    ```

## Build, deploy, run

```bash
source apps/coral.sh                                                # once per shell
coral cmake -G Ninja -S apps/edgetpuvision -B build/edgetpuvision   # download the models and labels
coral cmake --build build/edgetpuvision --target deploy             # fetch, patch, transfer to the board
coral cmake --build build/edgetpuvision --target run                # object detection full screen on HDMI (Ctrl-C to stop)
coral cmake --build build/edgetpuvision --target run-server         # object detection streamed to a browser (Ctrl-C to stop)
```

After running `run-server`, open `http://<board IP>:4664/` in a browser on the PC.

To run the other apps or to pass arguments, run the launcher script directly.

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh classify'
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh detect --displaymode window --threshold 0.4'
scripts/run.sh 'ETV_DURATION=10 bash ~/work/edgetpuvision/edgetpuvision.sh detect --displaymode none --print'
```

| Argument / variable | Meaning |
|---|---|
| `--displaymode fullscreen` / `window` / `none` | Full screen (default), window, or no display (an argument of `detect` and `classify`) |
| `--source` | The default is `/dev/video0:UYVY:1280x960:30/1`. Choose the resolution from `1280x960`, `1920x1080` and `2592x1944` |
| `--model`, `--labels` | Default to the model and labels deployed with the app (SSD MobileNet V2 for detection, MobileNet V2 for classification) |
| `--print` | Print the inference frame rate and the results to standard output |
| `--bitrate` | Streaming bitrate (an argument of `*_server`; the default is 4000000 bit/s). Upstream defaults to 1000000 bit/s, which shows noticeable block noise at 1280 × 960. In the measurement, x264 used about 160 % CPU at 1 Mbit/s and about 175 % at 4 Mbit/s, which is almost the same |
| `ETV_DURATION` | Exit after this many seconds; the exit status is then 0 |

## Test

```bash
coral ctest --test-dir build/edgetpuvision
```

ctest transfers the files to the board, runs object detection without a display for 10 seconds, and checks that inference ran and that the exit status is 0.

## Running apps kept outside edgetpuvision {#external-app}

The launcher script can also run an app kept outside edgetpuvision. Pass it a Python file that calls `run_app()` (display) or `run_server()` (streaming) of `edgetpuvision.apps`, and the name of the function in that file. The file's directory is added to the front of the Python module search path, so the app can import files in the same directory.

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/edgetpuvision_detect.py main_server --model ~/work/yolo26/yolo26n_320_qat'
```

When the function name ends in `server`, `--bitrate` defaults to 4 Mbit/s, as it does for `*_server`. `--model` and `--labels` have no defaults. For how to use it with YOLO26n, see the [YOLO26n app](yolo26.md#edgetpuvision).

## Changes from upstream

| Change | Reason |
|---|---|
| Replace the display element `glsvgoverlaysink` with `overlaycomposition` + `glimagesink` | The original element depends on OpenGL ES 3 and on PyGObject internals, and does not work with etnaviv (ES 2.0) or the current PyGObject. The SVG is rendered with librsvg and cairo, and the sink composites it onto the video on the GPU |
| Read the inference image back as RGBA and drop the alpha channel with `videoconvert` | etnaviv can read back only RGBA |
| Add a `queue` in front of the appsink and run the inference callback in a separate thread | To run downscaling on the GPU and inference in parallel, so that detection reaches 30 fps |
| In the camera display pipeline, convert to RGBA only once, in front of the `tee` | Converting separately in the display and inference branches is more work than the GPU can do at 30 fps |
| Disable QoS on the display sink and show late frames too | Under high GPU load, frames reach the sink after their deadline. With QoS enabled, the upstream elements dropped frames, and the display was about 27 fps in the measurement before this change |
| Limit overlay updates to 15 per second and transfer only the area that has content to the GPU | Every overlay update is a texture upload that waits for the GPU to finish. With an update on every frame, the display does not reach 30 fps |
| Make the `queue` of the inference branch in the streaming pipeline discard buffers when it is full (`leaky`) | So that slow inference does not hold back the video stream |
| Set `io-mode=dmabuf` on `v4l2src` | So that the GPU imports the capture buffers without a CPU copy |
| For full screen, embed `glimagesink` in a Gtk window and share one GL display between all elements | `glimagesink` on Wayland has no full-screen mode of its own |
| Use a GLib main loop, and load Gtk only when showing video on a display | A protocol error occurs when Gtk connects to Wayland from the streaming server's thread |
| Replace `VideoInfo.from_caps()`, `collections.Sequence` and `Structure.get_value()` | They are not available in GStreamer 1.26, Python 3.13 and PyGObject 3.50 |
| Copy the H.264 buffers before adding them to the streaming queue | The original code referenced the memory after unmapping it |
| Wait for the server to exit by polling instead of `signal.pause()` | The server could fail to exit when the signal was delivered to a thread other than the main thread |
| Regenerate `messages_pb2.py` with protoc 3.21 | The current protobuf cannot load the original file |
| Change the default `--source` to UYVY 1280 × 960 | To match the format of the mainline ov5645 driver |

## Limitations

- Using a video file or an image file as `--source` has not been tested.
- At start-up, the error `Cannot copy External OES textures` may be printed once. It does not affect operation.
