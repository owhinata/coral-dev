#!/usr/bin/env bash
# setup-board.sh — install what edgetpuvision needs on the board (run as root).
#
# Root file systems made with rootfs/build.sh (or, before it, with
# kernel/debian13/prepare-rootfs.sh) already have these packages; this is for
# boards that were set up before.
#
#   sudo bash ~/work/edgetpuvision/setup-board.sh
set -euo pipefail

# libpython3.13-dev: the GStreamer Python plugin loader opens libpython3.13.so,
# which only the -dev package ships.
# python3-numpy: glbox runs inside GStreamer with the system python3, not the
# PyCoral venv, so it needs the system NumPy.
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
  gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-gl \
  gstreamer1.0-python3-plugin-loader libpython3.13-dev \
  python3-gst-1.0 python3-gi python3-gi-cairo python3-cairo python3-opengl python3-pil python3-numpy \
  gir1.2-gtk-3.0 gir1.2-gst-plugins-base-1.0 gir1.2-gst-plugins-bad-1.0 gir1.2-rsvg-2.0
