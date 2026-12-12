# Cross-build environment for the Edge TPU userspace stack (libedgetpu + PyCoral)
# against LiteRT, targeting Debian 13 (trixie) arm64 / Python 3.13.
FROM debian:trixie
ENV DEBIAN_FRONTEND=noninteractive
RUN dpkg --add-architecture arm64 && apt-get update \
    && apt-get install -y --no-install-recommends \
       build-essential crossbuild-essential-arm64 cmake ninja-build git \
       ca-certificates curl unzip patch python3 pybind11-dev \
       debhelper dpkg-dev fakeroot \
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
