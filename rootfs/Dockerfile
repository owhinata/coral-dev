# Makes the arm64 root file system on a PC, and builds programs for it: the same compiler and
# libraries as on the board (Debian 13, GCC 14). Used by rootfs/build.sh and by the command
# "coral" of apps/coral.sh.
#   mmdebstrap, qemu-user-static, arch-test, uidmap: the root file system (rootfs/in-container.sh)
#   android-sdk-libsparse-utils, e2fsprogs: files of Mendel Linux, from its flash package
#   build-essential (flatc for this computer), debhelper, dpkg-dev, fakeroot, pybind11-dev,
#   the arm64 libraries: the Edge TPU runtime (edgetpu/CMakeLists.txt)
#   openssh-client, libnss-wrapper, mdt: the targets that use the board (cmake/coral-board.cmake)
FROM debian:trixie
ENV DEBIAN_FRONTEND=noninteractive
RUN dpkg --add-architecture arm64 && apt-get update \
    && apt-get install -y --no-install-recommends \
       arch-test ca-certificates mmdebstrap qemu-user-static uidmap \
       android-sdk-libsparse-utils e2fsprogs openssl \
       build-essential crossbuild-essential-arm64 cmake ninja-build pkgconf git \
       curl unzip patch python3 python3-venv pybind11-dev \
       debhelper dpkg-dev fakeroot \
       openssh-client libnss-wrapper \
       libusb-1.0-0-dev:arm64 libpython3.13-dev:arm64 \
    && rm -rf /var/lib/apt/lists/*
# NumPy C headers for cp313/aarch64 (headers only; taken from the PyPI wheel).
ARG NUMPY_VERSION=2.5.5
RUN mkdir -p /opt/numpy && cd /opt/numpy \
    && curl -fsSL "https://pypi.org/pypi/numpy/${NUMPY_VERSION}/json" \
       | python3 -c "import json,sys; print(next(f['url'] for f in json.load(sys.stdin)['urls'] if 'cp313-cp313-manylinux' in f['filename'] and 'aarch64' in f['filename']))" \
       | xargs curl -fsSL -o numpy.whl \
    && unzip -q numpy.whl 'numpy/_core/include/*' && rm numpy.whl
ENV NUMPY_INCLUDE_DIR=/opt/numpy/numpy/_core/include
# mdt finds the board on the network (scripts/resolve-ip.sh).
ARG MDT_VERSION=1.5.2
RUN python3 -m venv /opt/mdt \
    && /opt/mdt/bin/pip install --no-cache-dir "mendel-development-tool==${MDT_VERSION}" \
    && ln -s /opt/mdt/bin/mdt /usr/local/bin/mdt
# LiteRT for this computer, for the test inference-cpu-local of apps/pycoral-benchmark: the
# version of the board's venv (AI_EDGE_LITERT_VERSION in edgetpu/versions.env).
ARG AI_EDGE_LITERT_VERSION=2.4.1
RUN python3 -m venv /opt/litert \
    && /opt/litert/bin/pip install --no-cache-dir "ai-edge-litert==${AI_EDGE_LITERT_VERSION}" numpy
ENV PKG_CONFIG_LIBDIR=/usr/lib/aarch64-linux-gnu/pkgconfig:/usr/share/pkgconfig
