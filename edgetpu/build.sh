#!/usr/bin/env bash
# build.sh — Cross-build libedgetpu + PyCoral against LiteRT for the Coral Dev
# Board (Debian 13 arm64, Python 3.13) inside the coral-edgetpu-builder image.
#
# Usage:
#   edgetpu/build.sh image     # Docker image build
#   edgetpu/build.sh fetch     # clone pinned sources into edgetpu/src + patch
#   edgetpu/build.sh build     # host flatc, libedgetpu, _pywrap_coral
#   edgetpu/build.sh litert    # LiteRT C API shared library (libtensorflowlite_c.so)
#   edgetpu/build.sh package   # .deb packages + PyCoral wheel -> edgetpu/out/dist,
#                              # and the packages unpacked into edgetpu/out/sysroot
#   edgetpu/build.sh benchmark # LiteRT benchmark_model -> edgetpu/out/tools (not part of all)
#   edgetpu/build.sh shell     # interactive shell in the container
#   edgetpu/build.sh all       # image + fetch + build + litert + package
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
IMG=coral-edgetpu-builder
SRC="$SCRIPT_DIR/src"
OUT="$SCRIPT_DIR/out"
JOBS="${JOBS:-$(nproc)}"
# shellcheck source=versions.env
source "$SCRIPT_DIR/versions.env"

run() {
    docker run --rm -i $( [ -t 0 ] && echo -t ) \
        -u "$(id -u):$(id -g)" \
        -v "$SCRIPT_DIR:$SCRIPT_DIR" -w "$SCRIPT_DIR" \
        -e HOME=/tmp -e JOBS="$JOBS" \
        "$IMG" "$@"
}

clone_at() {  # <dir> <repo> <commit>
    local dir="$SRC/$1"
    if [ ! -d "$dir/.git" ]; then
        git init -q "$dir"
        git -C "$dir" remote add origin "$2"
    fi
    git -C "$dir" fetch -q --depth 1 origin "$3"
    git -C "$dir" checkout -q -f FETCH_HEAD
    git -C "$dir" clean -q -fdx
    if [ -f "$SCRIPT_DIR/patches/$1.patch" ]; then
        git -C "$dir" apply "$SCRIPT_DIR/patches/$1.patch"
    fi
}

cmd="${1:-all}"
case "$cmd" in
    image)
        # Same label as cmake/toolchain-coral-aarch64.cmake, which rebuilds the image when it differs.
        docker build --label "coral.dockerfile=$(sha256sum "$SCRIPT_DIR/docker/Dockerfile" | cut -d' ' -f1)" \
            -t "$IMG" "$SCRIPT_DIR/docker" ;;
    fetch)
        mkdir -p "$SRC"
        clone_at LiteRT "$LITERT_REPO" "refs/tags/$LITERT_TAG"
        clone_at libedgetpu "$LIBEDGETPU_REPO" "$LIBEDGETPU_COMMIT"
        clone_at libcoral "$LIBCORAL_REPO" "$LIBCORAL_COMMIT"
        clone_at pycoral "$PYCORAL_REPO" "$PYCORAL_COMMIT"
        ;;
    build)
        run bash -euo pipefail -c '
            # flatc for the build machine, same version as the LiteRT schema.
            cmake -G Ninja -S src/LiteRT/tflite/tools/cmake/native_tools/flatbuffers \
                  -B out/host-flatc -DCMAKE_BUILD_TYPE=Release
            cmake --build out/host-flatc -j"$JOBS"
            flatc=$(find "$PWD/out/host-flatc" -type f -name flatc -perm -u+x | head -1)
            cmake -G Ninja -S . -B out/build \
                  -DCMAKE_TOOLCHAIN_FILE="$PWD/cmake/toolchain-aarch64.cmake" \
                  -DHOST_FLATC="$flatc" -DTFLITE_HOST_TOOLS_DIR="$(dirname "$flatc")"
            cmake --build out/build -j"$JOBS" --target edgetpu_std edgetpu_max _pywrap_coral
            # A Python extension links with unresolved symbols allowed, so check
            # that nothing but libc/libstdc++/CPython/libedgetpu is left open.
            missing=$(aarch64-linux-gnu-nm -D --undefined-only out/build/pycoral/_pywrap_coral*.so \
                | awk "{print \$2}" | c++filt \
                | grep -E "^(tflite|coral|absl|google|flatbuffers|Eigen|ruy)::" || true)
            if [ -n "$missing" ]; then
                echo "Unresolved symbols in _pywrap_coral:" >&2; echo "$missing" >&2; exit 1
            fi
        ' ;;
    litert)
        # LiteRT's C API as a shared library for C/C++ apps on the board
        # (cmake/coral-edgetpu.cmake). With XNNPACK for the CPU ops; the Edge TPU
        # comes in as a delegate from libedgetpu (edgetpu_c.h).
        run bash -euo pipefail -c '
            source versions.env
            cmake -G Ninja -S src/LiteRT/tflite/tools/cmake/native_tools/flatbuffers \
                  -B out/host-flatc -DCMAKE_BUILD_TYPE=Release
            cmake --build out/host-flatc -j"$JOBS"
            flatc=$(find "$PWD/out/host-flatc" -type f -name flatc -perm -u+x | head -1)
            cmake -G Ninja -S src/LiteRT/tflite/c -B out/litert-c -DCMAKE_BUILD_TYPE=Release \
                  -DCMAKE_TOOLCHAIN_FILE="$PWD/cmake/toolchain-aarch64.cmake" \
                  -DTFLITE_HOST_TOOLS_DIR="$(dirname "$flatc")" \
                  -DTFLITE_ENABLE_XNNPACK=ON -DTFLITE_ENABLE_GPU=OFF -DTFLITE_ENABLE_NNAPI=OFF \
                  -DCMAKE_PROJECT_tensorflow-lite-c_INCLUDE="$PWD/cmake/litert-c-soname.cmake" \
                  -DLITERT_VERSION="$LITERT_VERSION"
            cmake --build out/litert-c -j"$JOBS" --target tensorflowlite_c
            ls -l out/litert-c/libtensorflowlite_c.so*
        ' ;;
    package)
        run ./package.sh ;;
    benchmark)
        # A separate LiteRT build: the benchmark tool wants XNNPACK for its CPU
        # numbers, while the library build above leaves it out. The Edge TPU is
        # used through --external_delegate_path=<libedgetpu.so.1>.
        run bash -euo pipefail -c '
            cmake -G Ninja -S src/LiteRT/tflite/tools/cmake/native_tools/flatbuffers \
                  -B out/host-flatc -DCMAKE_BUILD_TYPE=Release
            cmake --build out/host-flatc -j"$JOBS"
            flatc=$(find "$PWD/out/host-flatc" -type f -name flatc -perm -u+x | head -1)
            cmake -G Ninja -S src/LiteRT/tflite -B out/benchmark -DCMAKE_BUILD_TYPE=Release \
                  -DCMAKE_TOOLCHAIN_FILE="$PWD/cmake/toolchain-aarch64.cmake" \
                  -DTFLITE_HOST_TOOLS_DIR="$(dirname "$flatc")" \
                  -DTFLITE_ENABLE_XNNPACK=ON -DTFLITE_ENABLE_GPU=OFF -DTFLITE_ENABLE_NNAPI=OFF \
                  -DTFLITE_ENABLE_BENCHMARK_MODEL=ON
            cmake --build out/benchmark -j"$JOBS" --target benchmark_model
            mkdir -p out/tools
            aarch64-linux-gnu-strip -o out/tools/benchmark_model \
                out/benchmark/tools/benchmark/benchmark_model
            ls -l out/tools/benchmark_model
        ' ;;
    shell)
        run bash ;;
    all)
        "$0" image && "$0" fetch && "$0" build && "$0" litert && "$0" package ;;
    *)
        echo "Unknown command: $cmd" >&2; exit 1 ;;
esac
