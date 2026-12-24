# coral-dev

Embedded AI development environment for the Google Coral Dev Board.

[日本語版はこちら](README_ja.md)

## Overview

- CMake-based cross-compilation (aarch64-linux-gnu)
- One-command deploy & run via SSH/mdt
- AI inference with LiteRT (formerly TensorFlow Lite) + Edge TPU
- Bilingual documentation (JA/EN) with MkDocs

## Documentation

See the [Coral Dev Board Guide](https://owhinata.github.io/coral-dev/en/) for details.

## Quick Start

### Prerequisites

- Docker (`docker` must run without `sudo`). The apps are built in a container that has the
  cross-compiler, CMake and Ninja; its image is built automatically by the first `coral` command
- Python 3 (for the venv with mdt and mkdocs)
- For the apps that convert models (`mobilenetv4`, `yolo26`): CMake 3.19+ and Python 3.12 on the
  PC. They are configured with `cmake` on the PC, without `coral`

### Setup

```bash
# Create venv and install tools (mdt, mkdocs, etc.)
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### Build & Deploy

```bash
# Build (in the container; source once per shell)
source apps/coral.sh
coral cmake -G Ninja -S apps/<app> -B build/<app>
coral cmake --build build/<app>

# Deploy to board
coral cmake --build build/<app> --target deploy

# Run remotely
coral cmake --build build/<app> --target run
```

The Debian 13 root file system of the board is built on the PC in the same image: see
[rootfs/README.md](rootfs/README.md).

### Build Documentation Locally

```bash
.venv/bin/mkdocs serve
```

## License

[MIT](LICENSE)
