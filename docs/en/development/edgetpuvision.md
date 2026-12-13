# edgetpuvision

This runs Coral's official camera package, [edgetpuvision](https://coral.googlesource.com/edgetpuvision), on this repository's setup (mainline kernel, Debian 13, Weston). It classifies or detects objects in the CSI camera (OV5645) frames on the Edge TPU and either shows the result on the HDMI display or streams it to a browser.

```
OV5645 → v4l2src (UYVY 1280x960, DMABUF) → glupload ─┬→ overlaycomposition → glimagesink (display)
                                                      └→ glbox (GPU scaling) → appsink → Edge TPU → SVG
```

Scaling and colour conversion run on the GPU (etnaviv); only an image of the model's input size reaches the CPU. See [Notes on edgetpuvision](../technical/edgetpuvision.md) for how it works.

| App | Output | Measured (1280x960) |
|---|---|---|
| `detect` | HDMI (Weston) | inference about 17.5 fps (full screen), about 19 fps (window), about 22-23 fps (no display) |
| `classify` | HDMI (Weston) | inference about 25 fps (full screen), 30 fps (no display) |
| `detect_server` | browser (`http://<board IP>:4664/`) | stream about 14 fps, CPU about 180 % |
| `classify_server` | browser | stream about 14 fps, CPU about 170 % |

Inference is slower with the display on because the display and the scaling for inference share the GPU. The stream does not reach 30 fps because the i.MX 8M Quad has no hardware H.264 encoder, so 1280x960 is encoded in software with x264.

## Layout

The upstream source is not kept in this repository; a pinned commit is fetched and patched.

| File | Contents |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/965e668b8239e87f909290bc20ee18ac4304c5e6/apps/edgetpuvision/CMakeLists.txt) | Fetches upstream (commit `d17d7fdf`), applies the patch, downloads the models, deploys |
| [patches/0001-port-to-debian-13.patch](https://github.com/owhinata/coral-dev/blob/965e668b8239e87f909290bc20ee18ac4304c5e6/apps/edgetpuvision/patches/0001-port-to-debian-13.patch) | The changes made for the port |
| [src/edgetpuvision.sh](https://github.com/owhinata/coral-dev/blob/965e668b8239e87f909290bc20ee18ac4304c5e6/apps/edgetpuvision/src/edgetpuvision.sh) | Launcher on the board. Sets up the camera (`media-ctl`) and the environment |
| [src/run_app.py](https://github.com/owhinata/coral-dev/blob/965e668b8239e87f909290bc20ee18ac4304c5e6/apps/edgetpuvision/src/run_app.py) | Starts an app from the PyCoral venv with the system GStreamer (`gi`) and friends also importable |
| [src/setup-board.sh](https://github.com/owhinata/coral-dev/blob/965e668b8239e87f909290bc20ee18ac4304c5e6/apps/edgetpuvision/src/setup-board.sh) | Installs the required packages on the board |

## Prerequisites

- CMake 3.16 or later, git, and an internet connection (for the first fetch and the model download)
- The board runs a kernel with GPU, HDMI and camera support, and Weston is running ([Porting to mainline Linux 7.3](../technical/linux_mainline_port.md)). Streaming to a browser also needs Weston's display for the GPU scaling
- `~/.venvs/litert` (PyCoral) on the board
- GStreamer and related packages. A rootfs made with `prepare-rootfs.sh` has them. On a board set up before that, run this once after deploying:

    ```bash
    mdt shell
    sudo bash ~/work/edgetpuvision/setup-board.sh
    ```

## Build, deploy, run

```bash
cmake -B build/edgetpuvision -S apps/edgetpuvision            # download the models and labels
cmake --build build/edgetpuvision --target deploy            # fetch, patch, transfer to the board
cmake --build build/edgetpuvision --target run               # object detection full screen on HDMI (Ctrl-C to stop)
cmake --build build/edgetpuvision --target run-server        # object detection streamed to a browser (Ctrl-C to stop)
```

With `run-server`, open `http://<board IP>:4664/` in a browser on the PC.

For the other apps and arguments, call the launcher directly.

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh classify'
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh detect --displaymode window --threshold 0.4'
scripts/run.sh 'ETV_DURATION=10 bash ~/work/edgetpuvision/edgetpuvision.sh detect --displaymode none --print'
```

| Argument / variable | Meaning |
|---|---|
| `--displaymode fullscreen` / `window` / `none` | Full screen (default), window, no display (`detect`, `classify`) |
| `--source` | Default `/dev/video0:UYVY:1280x960:30/1`. Sizes: 1280x960, 1920x1080, 2592x1944 |
| `--model`, `--labels` | Default to the deployed models (SSD MobileNet V2 for detection, MobileNet V2 for classification) |
| `--print` | Print the inference rate and results to standard output |
| `--bitrate` | Stream bitrate (default 1000000 bit/s, `*_server`) |
| `ETV_DURATION` | Stop after this many seconds |

## Test

```bash
cd build/edgetpuvision && ctest
```

Runs detection without a display for 10 seconds and checks that inference took place.

## Changes from upstream

| Change | Reason |
|---|---|
| Display uses `overlaycomposition` + `glimagesink` instead of `glsvgoverlaysink` | The original element depends on OpenGL ES 3 and on PyGObject internals, and does not work with etnaviv (ES 2.0) and the current PyGObject. The SVG is drawn with librsvg and cairo, and the sink blends it on the GPU |
| The inference image is read back as RGBA and the alpha channel is dropped on the CPU | etnaviv can only read back RGBA |
| `v4l2src` uses `io-mode=dmabuf` | So the GPU imports the capture buffers without a CPU copy |
| Full screen embeds `glimagesink` in a Gtk window and shares one GL display between all elements | `glimagesink` on Wayland has no full screen mode of its own |
| The main loop is GLib's; Gtk is only loaded when a display is used | Gtk connecting to Wayland from the streaming server's thread causes a protocol error |
| `VideoInfo.from_caps()`, `collections.Sequence` and `Structure.get_value()` replaced | No longer available with GStreamer 1.26, Python 3.13 and PyGObject 3.50 |
| H.264 buffers are copied before being queued for the clients | The memory was referenced after it had been unmapped |
| The server waits by polling instead of `signal.pause()` | It could fail to exit when the signal landed on a thread other than the main one |
| `messages_pb2.py` regenerated with protoc 3.21 | The original file cannot be loaded by the current protobuf |
| Default `--source` changed to UYVY 1280x960 | To match the mainline ov5645 driver |

## Limitations

- Video and image files as `--source` were not tested.
- Browser streaming runs at about 14 fps (see above).
- One `Cannot copy External OES textures` error may be printed at start-up. It has no effect.
