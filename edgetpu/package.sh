#!/usr/bin/env bash
# package.sh <build dir> — Package the cross-built binaries. Run in the builder container by
# the package target of edgetpu/CMakeLists.txt.
#
# Produces in <build dir>/dist:
#   libedgetpu1-std / libedgetpu1-max / libedgetpu-dev .deb (arm64)
#   libtensorflowlite-c2 / libtensorflowlite-c-dev .deb (arm64): LiteRT's C API
#   pycoral wheels for cp313 / linux_aarch64, one per libedgetpu variant: each
#   bundles its libedgetpu.so.1 and carries the variant in its version
#   (...+litert<ver>.std / ...+litert<ver>.max)
# and in <build dir>/sysroot the board's packages unpacked, for linking apps.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# docker exec runs as a user without a home directory; dpkg-buildpackage wants one.
[ -w "${HOME:-/}" ] || export HOME=/tmp
source "$SCRIPT_DIR/versions.env"
BUILD="$(cd "$1" && pwd)"
DIST="$BUILD/dist"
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

# --- LiteRT C API (target tensorflowlite_c) ----------------------------------------------
# For C/C++ apps: libtensorflowlite_c.so.2 and the headers of the C API and the
# XNNPACK delegate, which include each other as "tflite/...". edgetpu_c.h includes
# "tensorflow/lite/c/common.h", so tensorflow/lite points to tflite.
LITERT_C="$BUILD/litert-c"
LITERT_SRC="$SCRIPT_DIR/src/LiteRT"
LIBDIR=usr/lib/aarch64-linux-gnu
deb_version="$LITERT_VERSION-1"
pkg_stage="$BUILD/deb-stage"

make_deb() {  # <package> <depends> <description>; contents in $pkg_stage/<package>
    local dir="$pkg_stage/$1"
    mkdir -p "$dir/DEBIAN" "$dir/usr/share/doc/$1"
    cp "$LITERT_SRC/LICENSE" "$dir/usr/share/doc/$1/copyright"
    cat > "$dir/DEBIAN/control" <<CONTROL
Package: $1
Version: $deb_version
Architecture: arm64
Maintainer: coral-dev <noreply@localhost>
Section: libs
Priority: optional
Depends: $2
Description: $3
 LiteRT $LITERT_VERSION (TensorFlow Lite) built from source for the Coral Dev
 Board, with the XNNPACK CPU delegate. Use libedgetpu (edgetpu_c.h) for the
 Edge TPU.
CONTROL
    dpkg-deb --root-owner-group --build "$dir" "$DIST/${1}_${deb_version}_arm64.deb" >/dev/null
}

rm -rf "$pkg_stage"
rt="$pkg_stage/libtensorflowlite-c2"
mkdir -p "$rt/$LIBDIR"
"$STRIP" --strip-unneeded -o "$rt/$LIBDIR/libtensorflowlite_c.so.$LITERT_VERSION" \
    "$LITERT_C/libtensorflowlite_c.so.$LITERT_VERSION"
ln -s "libtensorflowlite_c.so.$LITERT_VERSION" "$rt/$LIBDIR/libtensorflowlite_c.so.2"
mkdir -p "$rt/DEBIAN"
echo "activate-noawait ldconfig" > "$rt/DEBIAN/triggers"
make_deb libtensorflowlite-c2 "libc6, libstdc++6, libgcc-s1" "LiteRT C API (runtime)"

dev="$pkg_stage/libtensorflowlite-c-dev"
mkdir -p "$dev/$LIBDIR" "$dev/usr/include/tensorflow"
ln -s libtensorflowlite_c.so.2 "$dev/$LIBDIR/libtensorflowlite_c.so"
ln -s ../tflite "$dev/usr/include/tensorflow/lite"
for h in builtin_ops.h c/builtin_op_data.h c/c_api.h c/c_api_experimental.h c/c_api_types.h \
         c/common.h converter/core/c/builtin_op_data.h converter/core/c/tflite_types.h \
         core/async/c/types.h core/c/builtin_op_data.h core/c/c_api.h \
         core/c/c_api_experimental.h core/c/c_api_types.h core/c/common.h core/c/operator.h \
         delegates/xnnpack/xnnpack_delegate.h; do
    install -D -m 644 "$LITERT_SRC/tflite/$h" "$dev/usr/include/tflite/$h"
done
make_deb libtensorflowlite-c-dev "libtensorflowlite-c2 (= $deb_version)" "LiteRT C API (development files)"

# --- Sysroot for cross-building apps (cmake/coral-edgetpu.cmake) -------------------
# The packages of the board, unpacked: apps link against exactly what gets installed.
sysroot="$BUILD/sysroot"
rm -rf "$sysroot" && mkdir -p "$sysroot"
for deb in "$DIST"/libedgetpu1-std_*.deb "$DIST"/libedgetpu-dev_*.deb \
           "$DIST"/libtensorflowlite-c2_*.deb "$DIST"/libtensorflowlite-c-dev_*.deb; do
    dpkg-deb -x "$deb" "$sysroot"
done
# cmake/coral-edgetpu.cmake rebuilds the sysroot when versions.env changes.
sha256sum "$SCRIPT_DIR/versions.env" | cut -d' ' -f1 | tr -d '\n' > "$sysroot/.versions"

# --- PyCoral wheel -----------------------------------------------------------
# _pywrap_coral only needs the libedgetpu.so.1 soname, which both variants
# share, so the same extension goes into both wheels.
stage="$BUILD/wheel-stage"
for pair in std:throttled max:direct; do
    variant=${pair%%:*}
    rm -rf "$stage" && mkdir -p "$stage"
    cp -r "$SCRIPT_DIR/src/pycoral/pycoral" "$stage/pycoral"
    find "$stage" -name __pycache__ -prune -exec rm -rf {} +
    mkdir -p "$stage/pycoral/pybind"
    : > "$stage/pycoral/pybind/__init__.py"
    "$STRIP" --strip-unneeded -o "$stage/pycoral/pybind/_pywrap_coral.cpython-313-aarch64-linux-gnu.so" \
        "$BUILD/pycoral/_pywrap_coral.cpython-313-aarch64-linux-gnu.so"
    cp "$deb_src/out/${pair##*:}/aarch64/libedgetpu.so.1.0" "$stage/pycoral/pybind/libedgetpu.so.1"
    python3 "$SCRIPT_DIR/cmake/make_wheel.py" "$stage" "$DIST" --variant "$variant" \
        --litert-version "$LITERT_VERSION" --requires "ai-edge-litert==$AI_EDGE_LITERT_VERSION"
done
ls -l "$DIST"
