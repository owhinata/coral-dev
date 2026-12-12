#!/usr/bin/env bash
# install-board.sh — Install the LiteRT + PyCoral environment on the board.
#
# 1. Installs libedgetpu1-std and libedgetpu-dev system-wide with dpkg
#    (needs the board's sudo password).
# 2. Creates the venv ~/.venvs/litert (system Python 3.13) and installs
#    ai-edge-litert plus the PyCoral wheel built by edgetpu/build.sh.
#
# Usage: edgetpu/install-board.sh [--venv-only]
#   --venv-only  Skip step 1. No root is needed: the wheel bundles its own
#                libedgetpu.so.1.
#
# Environment variables:
#   CORAL_IP             IP address (optional, auto-detected via mdt if empty)
#   CORAL_SUDO_PASSWORD  Board sudo password (optional, prompted if empty)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/.." && pwd)"
DIST="$SCRIPT_DIR/out/dist"
VENV='$HOME/.venvs/litert'
REMOTE_DIR=/home/mendel/work/edgetpu-dist

system=1
case "${1:-}" in
    "") ;;
    --venv-only) system=0 ;;
    *) echo "Usage: $0 [--venv-only]" >&2; exit 2 ;;
esac

wheel=$(ls "$DIST"/pycoral-*-cp313-cp313-linux_aarch64.whl)
files=("$wheel")
if [ "$system" = 1 ]; then
    std=$(ls "$DIST"/libedgetpu1-std_*_arm64.deb)
    dev=$(ls "$DIST"/libedgetpu-dev_*_arm64.deb)
    files+=("$std" "$dev")
fi
mappings=()
for f in "${files[@]}"; do mappings+=("$f:$(basename "$f")"); done
CORAL_DEPLOY_DIR="$REMOTE_DIR" "$REPO/scripts/deploy.sh" "${mappings[@]}"

if [ "$system" = 1 ]; then
    if [ -z "${CORAL_SUDO_PASSWORD:-}" ]; then
        read -r -s -p 'Board sudo password: ' CORAL_SUDO_PASSWORD < /dev/tty
        printf '\n' > /dev/tty
    fi
    printf '%s\n' "$CORAL_SUDO_PASSWORD" | "$REPO/scripts/run.sh" \
        "sudo -S -p '' dpkg -i $REMOTE_DIR/$(basename "$std") $REMOTE_DIR/$(basename "$dev")"
fi

"$REPO/scripts/run.sh" "set -e
if [ ! -x $VENV/bin/python ]; then
    python3 -m venv --without-pip $VENV
fi
if ! $VENV/bin/python -m pip --version >/dev/null 2>&1; then
    # Debian's python3 ships without ensurepip unless python3-venv is installed.
    python3 -c 'import urllib.request; urllib.request.urlretrieve(\"https://bootstrap.pypa.io/get-pip.py\", \"/tmp/get-pip.py\")'
    $VENV/bin/python /tmp/get-pip.py --quiet
    rm -f /tmp/get-pip.py
fi
# The wheel pins the matching ai-edge-litert version.
$VENV/bin/python -m pip install --quiet --upgrade Pillow opencv-python-headless
$VENV/bin/python -m pip install --quiet --force-reinstall --no-deps \
    $REMOTE_DIR/$(basename "$wheel")
$VENV/bin/python -m pip install --quiet $REMOTE_DIR/$(basename "$wheel")
$VENV/bin/python -c '
import sys, numpy, PIL, ai_edge_litert, pycoral
from pycoral.utils import edgetpu
print(\"python\", sys.version.split()[0], \"numpy\", numpy.__version__, \"Pillow\", PIL.__version__)
print(\"ai-edge-litert\", ai_edge_litert.__version__, \"pycoral\", pycoral.__version__)
print(\"edgetpu runtime:\", edgetpu.get_runtime_version())
print(\"edgetpu devices:\", edgetpu.list_edge_tpus())
'"
