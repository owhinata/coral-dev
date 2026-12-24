# Displaying Images

This page describes how to display images on the HDMI output of the Coral Dev Board. Four methods (GStreamer, ImageMagick, OpenCV and Pillow) were tested on the board, and each of them displayed BMP, JPG, PNG and WebP images. The methods on this page were tested on Mendel Linux and have not been tested on this repository's current setup (mainline kernel, Debian 13) (see [Display Environment](#display-environment)).

## Display Environment { #display-environment }

The display stack of the Coral Dev Board used for the tests (Mendel Linux) is configured as follows.

- **Weston** (a Wayland compositor) runs by default.
- **XWayland** is enabled, so X11 applications also run without changes.
- `/dev/fb0` exists. However, the i.MX 8M display uses DRM/KMS, so writing to `/dev/fb0` directly requires stopping Weston.

On the current setup (mainline kernel, Debian 13), Weston also starts at boot. However, the socket of Weston is `/run/weston/wayland-1`. In a login shell, `/etc/profile.d/weston.sh` sets `WAYLAND_DISPLAY` to the absolute path `/run/weston/wayland-1` when the variable is unset or empty. In a non-login shell, set `XDG_RUNTIME_DIR=/run/weston` and `WAYLAND_DISPLAY=wayland-1`. In addition, the `weston.ini` of the rootfs (`rootfs/files/etc/xdg/weston/weston.ini`) has no setting that enables XWayland ([Porting to mainline Linux 7.3](linux_mainline_port.md)). Whether the commands on this page and the description of `/dev/fb0` apply to the current setup has not been tested.

## Method 1: GStreamer (Recommended)

This method displays the image as a Wayland window. Weston does not need to be stopped.

### Installation

```bash
sudo apt-get install gstreamer1.0-tools
```

### Command

```bash
WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 \
  gst-launch-1.0 filesrc location=<file> ! decodebin ! videoconvert ! imagefreeze ! waylandsink
```

`decodebin` detects the image format automatically and decodes it, so the same command displays BMP, JPG, PNG and WebP images.

!!! note "Screen not refreshing after exit"
    The screen may not update after GStreamer exits. If this happens, restart Weston with `sudo systemctl restart weston` to recover.

## Method 2: ImageMagick

This method displays the image through XWayland. Weston does not need to be stopped. The window provides GUI operations (zoom, rotate, color adjustment and so on), and the command is the shortest of the four methods.

### Installation

```bash
sudo apt-get install imagemagick
```

### Command

```bash
DISPLAY=:0 display -geometry +0+0 <file>
```

Without `-geometry +0+0`, the window may be placed at the bottom of the screen, and part of the image may not be shown.

## Method 3: OpenCV (python3-opencv)

This method displays the image through XWayland. Weston does not need to be stopped. A single library both draws the inference results (rectangles, text and so on) and displays the image.

### Installation

```bash
sudo apt-get install python3-opencv
```

!!! warning "pip install cannot be used"
    In the tested environment (Mendel Linux), `pip install opencv-python-headless` failed while building numpy. Install the package with apt.

### Code Example

```python
import cv2
import os

os.environ["WAYLAND_DISPLAY"] = "wayland-0"
os.environ["XDG_RUNTIME_DIR"] = "/run/user/1000"

img = cv2.imread("<file>")
cv2.imshow("viewer", img)
cv2.waitKey(0)
cv2.destroyAllWindows()
```

## Method 4: Pillow + GStreamer

This method loads the image with Pillow, converts it to raw pixel data (raw bytes), and pipes the data into GStreamer's `rawvideoparse`. Pillow is pre-installed, so it needs no additional installation. GStreamer is required.

GStreamer's `decodebin` alone can display the same image. This method is useful **only when the image needs processing in Python before display**.

## Comparison

| Method | Package | Stop Weston | Notes |
|--------|---------|:-----------:|-------|
| GStreamer | `gstreamer1.0-tools` | Not required | Runs from the command line alone. The pipeline can be configured flexibly |
| ImageMagick | `imagemagick` | Not required | GUI operations. Shortest command |
| OpenCV | `python3-opencv` (apt) | Not required | Easy to integrate into a Python inference pipeline |
| Pillow + GStreamer | `gstreamer1.0-tools` | Not required | Displays the image after processing it in Python |

## Supported Formats

Display of BMP, JPG, PNG and WebP images was verified on the board with all four methods.
