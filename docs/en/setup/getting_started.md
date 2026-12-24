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

## 5. App Build Environment { #cross-compiler }

Apps are built in a container started from the Docker image `coral-rootfs-builder` ([rootfs/Dockerfile](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/rootfs/Dockerfile)). The image is Debian 13 and uses the same GCC 14 and glibc / libstdc++ as the board. The compiler, CMake, Ninja, git and mdt are in the image, so the only thing to install on the host PC for building is Docker (`docker` must run without `sudo`).

```bash
source apps/coral.sh                                    # once per shell; works in bash and zsh
coral cmake -G Ninja -S apps/hello_world -B build/hello_world
coral cmake --build build/hello_world                   # build
coral cmake --build build/hello_world --target deploy   # transfer the files whose contents changed to the board
coral cmake --build build/hello_world --target run      # deploy, then run on the board (Ctrl-C to stop)
coral ctest --test-dir build/hello_world                # tests; add -LE board for only the tests that do not use the board
```

`coral` runs the command given as its arguments inside the container ([apps/coral.sh](https://github.com/owhinata/coral-dev/blob/9a7f5221d72537a1aa16709b74c58fd907efde7a/apps/coral.sh)).

- It works in any directory inside the repository. The container mounts the repository at the same path as on the host PC. Therefore, keep the source and build directories inside the repository (for example, `build/`).
- The CMake toolchain file (`cmake/aarch64-toolchain.cmake`) is set automatically through the environment variable `CMAKE_TOOLCHAIN_FILE`.
- The container shares the network of the host PC and mounts the directory of mdt's SSH key (`~/.config/mdt`) read-only. `deploy`, `run` and the tests that use the board connect to the board over SSH with this key. The board is found with mdt. When the environment variable `CORAL_IP` is set, they connect to that address.
- The first run builds the image, which takes a few minutes (it needs internet access). When `rootfs/Dockerfile` changes, the image is rebuilt on the next run.
- With the `source` line (full path) in `~/.bashrc`, the command is available in new shells. From a script, run it as `apps/coral.sh cmake ...`.
- [MobileNetV4](../development/mobilenetv4.md) and [YOLO26](../development/yolo26.md) convert their models with Python on the host PC. Therefore, these two apps are configured and built with `cmake` on the host PC, without `coral`. Their `deploy`, `run` and tests connect to the board in the same way as the other apps.

!!! note "Build directories created with the previous method"
    Configure the app build directories that were created with `cmake` on the host PC and the toolchain file `cmake/toolchain-coral-aarch64.cmake` again with `--fresh` (for example: `coral cmake --fresh -G Ninja -S apps/hello_world -B build/hello_world`). The build directory of the Edge TPU runtime (`build/edgetpu`) cannot be configured again with `--fresh`. Its configuration exits with an error, so remove the directory (`rm -rf build/edgetpu`) and build it again. Configure the build directories of MobileNetV4 and YOLO26 again with `-URUN_COMMAND` (for example: `cmake -URUN_COMMAND -S apps/yolo26 -B build/yolo26`). The old cache holds the command of the `run` target, and with it the command that `run` runs does not change when you change an option such as the input size.

## Next Steps

Once the environment is ready, try building and deploying with [Hello World](../development/hello_world.md).
