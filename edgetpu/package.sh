#!/usr/bin/env bash
# package.sh — Package the cross-built binaries (run inside the container via
# `edgetpu/build.sh package`).
#
# Produces in edgetpu/out/dist:
#   libedgetpu1-std / libedgetpu1-max / libedgetpu-dev .deb (arm64)
#   pycoral wheel for cp313 / linux_aarch64, bundling libedgetpu.so.1 (std)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/versions.env"
BUILD="$SCRIPT_DIR/out/build"
DIST="$SCRIPT_DIR/out/dist"
STRIP=aarch64-linux-gnu-strip
rm -rf "$DIST" && mkdir -p "$DIST"

# --- Debian packages (libedgetpu/debian, which packages prebuilt binaries) ---
deb_src="$SCRIPT_DIR/src/libedgetpu"
for variant in throttled direct; do
    mkdir -p "$deb_src/out/$variant/aarch64"
    "$STRIP" --strip-unneeded -o "$deb_src/out/$variant/aarch64/libedgetpu.so.1.0" \
        "$BUILD/libedgetpu/$variant/aarch64/libedgetpu.so.1.0"
done
(cd "$deb_src" && dpkg-buildpackage -b -a arm64 -d -us -uc -tc)
mv "$SCRIPT_DIR"/src/libedgetpu*.deb "$DIST/"
rm -f "$SCRIPT_DIR"/src/libedgetpu_*.buildinfo "$SCRIPT_DIR"/src/libedgetpu_*.changes

# --- PyCoral wheel -----------------------------------------------------------
stage="$SCRIPT_DIR/out/wheel-stage"
rm -rf "$stage" && mkdir -p "$stage"
cp -r "$SCRIPT_DIR/src/pycoral/pycoral" "$stage/pycoral"
find "$stage" -name __pycache__ -prune -exec rm -rf {} +
mkdir -p "$stage/pycoral/pybind"
: > "$stage/pycoral/pybind/__init__.py"
"$STRIP" --strip-unneeded -o "$stage/pycoral/pybind/_pywrap_coral.cpython-313-aarch64-linux-gnu.so" \
    "$BUILD/pycoral/_pywrap_coral.cpython-313-aarch64-linux-gnu.so"
cp "$deb_src/out/throttled/aarch64/libedgetpu.so.1.0" "$stage/pycoral/pybind/libedgetpu.so.1"
python3 "$SCRIPT_DIR/cmake/make_wheel.py" "$stage" "$DIST" \
    --litert-version "$LITERT_VERSION" --requires "ai-edge-litert==$AI_EDGE_LITERT_VERSION"
ls -l "$DIST"
