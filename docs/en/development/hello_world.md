# Hello World

A minimal application that runs on the Coral Dev Board.
Use this to verify the cross-compile, deploy, and run workflow.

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

[`apps/hello_world/CMakeLists.txt`](https://github.com/owhinata/coral-dev/blob/8fd917a95bfcf00101f0c7ddb712c1dc2a49f485/apps/hello_world/CMakeLists.txt)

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

Including `coral-deploy.cmake` adds the `deploy` and `run` targets.

- **`DEPLOY_DIR`**: Target directory on the board
- **`DEPENDS`**: Targets to build before deploying
- **`FILES`**: Files to transfer (`local_path:remote_filename`)
- **`COMMAND`**: Command to execute remotely

## Build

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

Only the files whose contents (SHA-256) differ from the copy on the board are sent, and nothing when nothing has changed. To send everything again, use `--target deploy-force` (or `--force` when calling [scripts/deploy.sh](https://github.com/owhinata/coral-dev/blob/62a8a2a89d6ca6187b0bd5611b0c1d7a2a26cfc8/scripts/deploy.sh) directly).

## Run

Execute the application remotely on the board. `run` deploys first, so it also builds and transfers what has changed.

```bash
cmake --build build/hello_world --target run
```

Ctrl-C stops the program on the board as well.

Expected output:

```
Hello from Coral Dev Board!
```
