# Getting Started

This page gives the initial setup steps for the Coral Dev Board. The steps are for Mendel Linux, the factory-installed OS. For the migration to Debian 13, see [Migrating the Coral Dev Board to Debian 13](../technical/debian13_migration.md).

## Prerequisites

- Coral Dev Board
- USB-C cable (one that supports data transfer)
- USB serial adapter (used for the initial setup)
- microSD card (with the OS already written, or one to write it to)
- Host PC (Linux / macOS)

## 1. Flash Mendel Linux

!!! note "Factory State"
    A new Coral Dev Board comes with Mendel Linux pre-installed.
    Perform this step only if you need to reinstall the OS.

Follow the steps in the official documentation to flash Mendel Linux.

[Get started with the Dev Board | Coral](https://coral.ai/docs/dev-board/get-started/)

## 2. Install MDT

Install the Mendel Development Tool (mdt) on the host PC.
Create a Python virtual environment in the repository root and install the dependencies.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

!!! tip "PATH Setup"
    Either add `.venv/bin` to the PATH environment variable, or run the tools by path, such as `.venv/bin/mdt`.

## 3. Connect to the Board

Connect the host PC and the Coral Dev Board with a USB-C cable.

```bash
# Detect the board
mdt devices

# Log in to the board's shell
mdt shell
```

!!! note "Automatic SSH Key Management"
    mdt automatically generates an SSH key on the first connection and saves it in `~/.config/mdt/keys/mdt.key`.
    The deploy scripts also use this key, so you do not need to set up an SSH key manually.

## 4. Network Configuration

Set up Wi-Fi on the board.

```bash
# Run inside mdt shell
nmcli dev wifi connect <SSID> password <PASSWORD>

# Check the IP address
ip addr show wlan0
```

## 5. Cross-Compiler { #cross-compiler }

C/C++ apps are built with the cross-compiler inside the Docker image `coral-edgetpu-builder` ([edgetpu/docker/Dockerfile](https://github.com/owhinata/coral-dev/blob/main/edgetpu/docker/Dockerfile)). The image is Debian 13 and uses the same GCC 14 and glibc / libstdc++ as the board.

The cross-compiler is inside the Docker image, so you do not need to install a compiler on the host PC. The host PC needs Docker (`docker` must run without `sudo`), CMake, and Ninja, which the command examples in this guide use (`-G Ninja`).

- When you run `cmake` with the toolchain file `cmake/toolchain-coral-aarch64.cmake`, it builds the image at that point if the image is missing or the Dockerfile has changed (the first build takes a few minutes, and building the image needs internet access).
- The compiler that CMake calls is a wrapper (`cmake/docker/`) that runs the compiler in the image. The wrapper mounts the repository in the container at the same path as on the host PC. Therefore, keep the source and build directories inside the repository (for example, `build/`).
- The wrapper keeps one container running for each pair of user and repository (`coral-builder-<uid>-<number>`) and runs the compiler in it with `docker exec` for each compile. This is faster than starting a container for each compile. In the measurement, a C++ build of 1000 files (16 in parallel) went from 73 s to 32 s (it took 19 s when built directly inside the container). The container stops automatically after 30 minutes without use. When the image has been rebuilt, the container is replaced with one from the new image the next time `cmake` configures a build.

## Next Steps

Once the environment is ready, try building and deploying with [Hello World](../development/hello_world.md).
