# Getting Started

Initial setup instructions for the Coral Dev Board.

## Prerequisites

- Coral Dev Board
- USB-C cable (data-capable)
- USB serial adapter (for initial setup)
- microSD card (pre-flashed or for flashing)
- Host PC (Linux / macOS)

## 1. Flash Mendel Linux

!!! note "Factory State"
    New Coral Dev Boards come with Mendel Linux pre-installed.
    Only perform this step if you need to re-flash the OS.

Follow the official documentation to flash Mendel Linux:

[Get started with the Dev Board | Coral](https://coral.ai/docs/dev-board/get-started/)

## 2. Install MDT

Install the Mendel Development Tool (mdt) on your host PC.
Create a virtual environment in the project root and install the dependencies.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

!!! tip "PATH Setup"
    Either add `.venv/bin` to your PATH, or run tools with their full path like `.venv/bin/mdt`.

## 3. Connect to the Board

Connect the Coral Dev Board to your host PC via USB-C.

```bash
# Detect the board
mdt devices

# Access the shell
mdt shell
```

!!! note "Automatic SSH Key Management"
    mdt automatically generates an SSH key on first connection and stores it at `~/.config/mdt/keys/mdt.key`.
    The deploy scripts also use this key, so no manual SSH key setup is required.

## 4. Network Configuration

Set up Wi-Fi:

```bash
# Run inside mdt shell
nmcli dev wifi connect <SSID> password <PASSWORD>

# Check IP address
ip addr show wlan0
```

## 5. Cross-Compiler { #cross-compiler }

C/C++ apps are built with the cross-compiler inside the Docker image `coral-edgetpu-builder` ([edgetpu/docker/Dockerfile](https://github.com/owhinata/coral-dev/blob/main/edgetpu/docker/Dockerfile)). The image is Debian 13 with the same GCC 14 and glibc / libstdc++ as the board.

Only Docker is needed (`docker` must run without `sudo`); no compiler has to be installed.

- Running `cmake` with the toolchain file `cmake/toolchain-coral-aarch64.cmake` builds the image on the spot if it is missing or the Dockerfile has changed (a few minutes the first time).
- The compiler that CMake calls is a wrapper (`cmake/docker/`) that runs the compiler in the image. It mounts the repository at the same path inside the container, so keep the source and build directories inside the repository (e.g. `build/`).
- The wrapper keeps one container per user and repository running (`coral-builder-<uid>-<number>`) and runs each compile in it with `docker exec`. This is faster than starting a container per compile: a C++ build of 1000 files (16 in parallel) went from 73 s to 32 s (19 s when built directly inside the container). The container stops by itself after 30 minutes without use, and it is replaced at the next `cmake` configure when the image has been rebuilt.

## Next Steps

Once the environment is ready, try building and deploying with [Hello World](../development/hello_world.md).
