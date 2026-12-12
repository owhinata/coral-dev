#!/usr/bin/env bash
# install-board.sh — Install the LiteRT + PyCoral environment on the board.
#
# Creates the venv ~/.venvs/litert (system Python 3.13) and installs
# ai-edge-litert plus the PyCoral wheel built by edgetpu/build.sh. No root is
# needed: libedgetpu.so.1 is bundled inside the wheel, and the Mendel-era
# /usr/lib/aarch64-linux-gnu/libedgetpu.so.1 used by ~/.venvs/pycoral
# (Python 3.7) is left untouched.
#
# Environment variables:
#   CORAL_IP  IP address (optional, auto-detected via mdt if empty)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/.." && pwd)"
source "$SCRIPT_DIR/versions.env"
VENV='$HOME/.venvs/litert'
REMOTE_DIR=/home/mendel/work/edgetpu-dist

wheel=$(ls "$SCRIPT_DIR"/out/dist/pycoral-*-cp313-cp313-linux_aarch64.whl)
CORAL_DEPLOY_DIR="$REMOTE_DIR" "$REPO/scripts/deploy.sh" "$wheel:$(basename "$wheel")"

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
$VENV/bin/python -m pip install --quiet --upgrade \
    ai-edge-litert==$AI_EDGE_LITERT_VERSION Pillow opencv-python-headless
$VENV/bin/python -m pip install --quiet --force-reinstall --no-deps \
    $REMOTE_DIR/$(basename "$wheel")
$VENV/bin/python -c '
import sys, numpy, PIL, ai_edge_litert, pycoral
from pycoral.utils import edgetpu
print(\"python\", sys.version.split()[0], \"numpy\", numpy.__version__, \"Pillow\", PIL.__version__)
print(\"ai-edge-litert\", ai_edge_litert.__version__, \"pycoral\", pycoral.__version__)
print(\"edgetpu runtime:\", edgetpu.get_runtime_version())
print(\"edgetpu devices:\", edgetpu.list_edge_tpus())
'"
