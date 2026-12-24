#!/usr/bin/env bash
# edgetpuvision.sh — run an edgetpuvision app on the board.
#
# usage: edgetpuvision.sh APP [edgetpuvision arguments...]
#        edgetpuvision.sh FILE.py FUNCTION [arguments...]
#   APP: detect | classify            (HDMI display, needs Weston)
#        detect_server | classify_server  (browser: http://<board>:4664/)
#   FILE.py FUNCTION: an app kept outside edgetpuvision (see run_app.py), e.g.
#        ~/work/yolo26/edgetpuvision_detect.py main_server --model ~/work/yolo26/yolo26n_320
#
# --model / --labels of the built-in apps default to the models deployed next to
# this script, --source defaults to the CSI camera (/dev/video0:UYVY:1280x960:30/1),
# and --bitrate of the servers (APP *_server, FUNCTION *server) to 4 Mbit/s
# (upstream: 1 Mbit/s, which looks blocky at 1280x960; x264 needs about the same
# CPU for both).
#
# Environment variables:
#   ETV_DURATION   Stop after this many seconds (default: run until Ctrl-C)
#   BOARD_PYTHON   Python with PyCoral (default: ~/.litert/bin/python)
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON="${BOARD_PYTHON:-$HOME/.litert/bin/python}"

usage="usage: edgetpuvision.sh detect|classify|detect_server|classify_server [arguments...]
       edgetpuvision.sh FILE.py FUNCTION [arguments...]"
app="${1:?$usage}"
shift
app_args=("$app")
server=0
[[ "$app" == *_server ]] && server=1

model=""
labels=""
case "$app" in
  *.py)
    function="${1:?$usage}"
    shift
    app_args=("$(readlink -f "$app")" "$function")  # absolute: the app runs from $DIR
    [[ "$function" == *server ]] && server=1 ;;
  detect*)
    model="$DIR/ssd_mobilenet_v2_coco_quant_postprocess_edgetpu.tflite"
    labels="$DIR/coco_labels.txt" ;;
  classify*)
    model="$DIR/mobilenet_v2_1.0_224_quant_edgetpu.tflite"
    labels="$DIR/imagenet_labels.txt" ;;
  *)
    echo "Unknown app: $app" >&2; exit 1 ;;
esac

source="/dev/video0:UYVY:1280x960:30/1"
has_model=0
has_source=0
has_bitrate=0
prev=""
for arg in "$@"; do
  case "$prev" in
    --source) source="$arg"; has_source=1 ;;
    --model) has_model=1 ;;
    --bitrate) has_bitrate=1 ;;
  esac
  prev="$arg"
done
args=("$@")
if [ "$has_model" = 0 ] && [ -n "$model" ]; then
  args+=(--model "$model" --labels "$labels")
fi
[ "$has_source" = 1 ] || args+=(--source "$source")
if [ "$server" = 1 ] && [ "$has_bitrate" = 0 ]; then
  args+=(--bitrate 4000000)
fi

# The mainline CSI pipeline has to be told the frame size on every entity
# before capturing (the OV5645 offers 1280x960, 1920x1080 and 2592x1944).
if [[ "$source" =~ ^/dev/video[0-9]+:[^:]+:([0-9]+)x([0-9]+): ]]; then
  size="${BASH_REMATCH[1]}x${BASH_REMATCH[2]}"
  for entity in 'ov5645 1-003c' 'imx8mq-mipi-csi2 30a70000.csi' 'csi'; do
    media-ctl -d /dev/media0 -V "'$entity':0 [fmt:UYVY8_1X16/$size field:none]"
  done
fi

# Weston's socket; login shells get these from /etc/profile.d/weston.sh.
if [ -z "${WAYLAND_DISPLAY:-}" ] && [ -S /run/weston/wayland-1 ]; then
  export XDG_RUNTIME_DIR=/run/weston WAYLAND_DISPLAY=wayland-1
fi
export GST_PLUGIN_PATH="$DIR/plugins${GST_PLUGIN_PATH:+:$GST_PLUGIN_PATH}"

cd "$DIR"
cmd=("$PYTHON" "$DIR/run_app.py" "${app_args[@]}" "${args[@]}")
if [ -n "${ETV_DURATION:-}" ]; then
  status=0
  timeout -s INT "$ETV_DURATION" "${cmd[@]}" || status=$?
  # 124: timeout stopped the app, as asked. The tests on the board need the status 0.
  [ "$status" != 124 ] || status=0
  exit "$status"
fi
exec "${cmd[@]}"
