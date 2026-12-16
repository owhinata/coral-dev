#!/usr/bin/env bash
# install-board.sh — Install the LiteRT + PyCoral environment on the board.
#
# 1. Installs libedgetpu1-<variant>, libedgetpu-dev and LiteRT's C API
#    (libtensorflowlite-c2, libtensorflowlite-c-dev; for C/C++ apps) system-wide
#    with dpkg (needs the board's sudo password). The other libedgetpu variant
#    is removed first: the two packages conflict.
# 2. Creates the venv ~/.litert (system Python 3.13) and installs
#    ai-edge-litert plus the PyCoral wheel of the same variant built by
#    the edgetpu project (cmake --build build/edgetpu).
#
# Usage: edgetpu/install-board.sh [--venv-only] [--variant std|max]
#                                 [--accept-max-warning]
#   --venv-only  Skip step 1. No root is needed: the wheel bundles its own
#                libedgetpu.so.1.
#   --variant    libedgetpu variant (default: std). std throttles a USB
#                Accelerator, max runs it at full clock (it gets hot). The
#                on-board PCIe Edge TPU behaves the same with both.
#   --accept-max-warning
#                Required with --variant max: confirms that you have read the
#                heat warning this script prints for the max variant. It is
#                also passed to the libedgetpu1-max package, which otherwise
#                asks the same question and cannot be installed unattended.
#
# Environment variables:
#   CORAL_IP             IP address (optional, auto-detected via mdt if empty)
#   CORAL_SUDO_PASSWORD  Board sudo password (optional, prompted if empty)
#   EDGETPU_BUILD_DIR    Build directory of the edgetpu project (default: build/edgetpu)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/.." && pwd)"
DIST="${EDGETPU_BUILD_DIR:-$REPO/build/edgetpu}/dist"
VENV='$HOME/.litert'
REMOTE_DIR=/home/mendel/work/edgetpu-dist

system=1
variant=std
accepted=0
usage() { echo "Usage: $0 [--venv-only] [--variant std|max] [--accept-max-warning]" >&2; exit 2; }
while [ $# -gt 0 ]; do
    case "$1" in
        --venv-only) system=0 ;;
        --variant) variant="${2:-}"; shift ;;
        --variant=*) variant="${1#*=}" ;;
        --accept-max-warning) accepted=1 ;;
        *) usage ;;
    esac
    shift
done
case "$variant" in
    std) other=max ;;
    max) other=std ;;
    *) usage ;;
esac
if [ "$variant" = max ] && [ "$accepted" != 1 ]; then
    cat >&2 <<'WARNING'
The max variant runs a Coral USB Accelerator at the maximum operating frequency.

Warning (from the libedgetpu1-max package): the USB Accelerator may heat up
during operation, depending on the workload and operating frequency. Touching
the metal part after it has been operating for an extended period of time may
lead to discomfort and/or skin burns. With the maximum operating frequency the
USB Accelerator should be operated at an ambient temperature of 25 C or less
(35 C or less with the reduced frequency of the std variant). Google does not
accept any responsibility for any loss or damage if the device is operated
outside of the recommended ambient temperature range.

Nothing was changed. To continue, run again with --accept-max-warning.
WARNING
    exit 2
fi

wheel=$(ls "$DIST"/pycoral-*."$variant"-cp313-cp313-linux_aarch64.whl)
files=("$wheel")
if [ "$system" = 1 ]; then
    lib=$(ls "$DIST"/libedgetpu1-"$variant"_*_arm64.deb)
    dev=$(ls "$DIST"/libedgetpu-dev_*_arm64.deb)
    litert=$(ls "$DIST"/libtensorflowlite-c2_*_arm64.deb)
    litert_dev=$(ls "$DIST"/libtensorflowlite-c-dev_*_arm64.deb)
    files+=("$lib" "$dev" "$litert" "$litert_dev")
fi
mappings=()
for f in "${files[@]}"; do mappings+=("$f:$(basename "$f")"); done
CORAL_DEPLOY_DIR="$REMOTE_DIR" "$REPO/scripts/deploy.sh" "${mappings[@]}"

if [ "$system" = 1 ]; then
    if [ -z "${CORAL_SUDO_PASSWORD:-}" ]; then
        read -r -s -p 'Board sudo password: ' CORAL_SUDO_PASSWORD < /dev/tty
        printf '\n' > /dev/tty
    fi
    # libedgetpu-dev depends on whichever variant is installed, so it goes
    # away together with the other variant and comes back with this one.
    printf '%s\n' "$CORAL_SUDO_PASSWORD" | "$REPO/scripts/run.sh" \
        "sudo -S -p '' sh -c 'set -e
if [ $variant = max ]; then
    # Answer the package question (see --accept-max-warning above).
    echo libedgetpu1-max libedgetpu/accepted-eula boolean true | debconf-set-selections
fi
if dpkg -s libedgetpu1-$other >/dev/null 2>&1; then
    dpkg -r libedgetpu-dev libedgetpu1-$other
fi
dpkg -i $REMOTE_DIR/$(basename "$lib") $REMOTE_DIR/$(basename "$dev") \
        $REMOTE_DIR/$(basename "$litert") $REMOTE_DIR/$(basename "$litert_dev")'"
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
'
$VENV/bin/python -m pip list 2>/dev/null | grep -i '^pycoral '
dpkg -l 'libedgetpu*' 'libtensorflowlite*' 2>/dev/null | awk '/^ii/ {print \$2, \$3}'"
