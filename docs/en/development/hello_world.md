# Hello World

This is a minimal application that runs on the Coral Dev Board.
Use the steps on this page to verify the workflow of cross-compiling, deploying and running an application.
As a prerequisite, the steps in the [Getting Started guide](../setup/getting_started.md) must be complete, and the host PC must have Docker, CMake 3.16 or later and Ninja installed.

## Source Code

### main.c

[`apps/hello_world/src/main.c`](https://github.com/owhinata/coral-dev/blob/8fd917a95bfcf00101f0c7ddb712c1dc2a49f485/apps/hello_world/src/main.c)

```c
#include <stdio.h>

int main(void) {
  printf("Hello from Coral Dev Board!\n");
  return 0;
}
```

### CMakeLists.txt

[`apps/hello_world/CMakeLists.txt`](https://github.com/owhinata/coral-dev/blob/50423880db86633992f88bc05697fc655503a119/apps/hello_world/CMakeLists.txt)

```cmake
cmake_minimum_required(VERSION 3.16)
project(hello_world C)

add_executable(hello_world src/main.c)

# Deploy / Run
include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-deploy.cmake)

coral_add_deploy_target(
    DEPLOY_DIR /home/mendel/work/hello_world
    DEPENDS hello_world
    FILES "$<TARGET_FILE:hello_world>:hello_world"
)

coral_add_run_target(
    COMMAND /home/mendel/work/hello_world/hello_world
)
```

Including `coral-deploy.cmake` and calling the CMake helper functions `coral_add_deploy_target()` and `coral_add_run_target()` adds the `deploy` and `run` targets. The arguments have the following meanings.

- **`DEPLOY_DIR`**: Destination directory on the board
- **`DEPENDS`**: Targets to build before deploying
- **`FILES`**: Files to transfer (in the form `local_path:remote_filename`)
- **`COMMAND`**: Command to run on the board

## Build

Run the following commands from the repository root.

```bash
cmake -G Ninja -B build/hello_world -S apps/hello_world \
    -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
cmake --build build/hello_world
```

## Deploy

Transfer the built binary to the Coral Dev Board.

```bash
cmake --build build/hello_world --target deploy
```

`deploy` transfers only the files whose contents (SHA-256) differ from the files on the board. When nothing has changed, it transfers nothing. To transfer all files again, use `--target deploy-force` (or `--force` when running [scripts/deploy.sh](https://github.com/owhinata/coral-dev/blob/62a8a2a89d6ca6187b0bd5611b0c1d7a2a26cfc8/scripts/deploy.sh) directly).

## Run

The `run` target runs the built program on the board. `run` runs `deploy` first, so the program runs after the build and the transfer.

```bash
cmake --build build/hello_world --target run
```

Pressing Ctrl-C also terminates the program on the board.

When the program runs successfully, it prints the following.

```
Hello from Coral Dev Board!
```
