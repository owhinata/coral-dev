# Hello World

This is a minimal application that runs on the Coral Dev Board.
Use the steps on this page to verify the workflow of cross-compiling, deploying and running an application.
As a prerequisite, the steps in the [Getting Started guide](../setup/getting_started.md) must be complete, and Docker must be usable on the host PC. The compiler, CMake and Ninja are in the container ([App Build Environment](../setup/getting_started.md#cross-compiler)).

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

[`apps/hello_world/CMakeLists.txt`](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/hello_world/CMakeLists.txt)

```cmake
cmake_minimum_required(VERSION 3.16)
project(hello_world C)

add_executable(hello_world src/main.c)

# What the target deploy copies to the board
install(TARGETS hello_world DESTINATION .)

include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/coral-board.cmake)
coral_add_board_targets(RUN "./hello_world")

# On the computer, in QEMU
add_test(NAME hello COMMAND hello_world)
set_tests_properties(hello PROPERTIES PASS_REGULAR_EXPRESSION "Hello")
coral_add_board_test(hello-board "./hello_world" "Hello")
```

`install()` names the files to transfer to the board. Including [`cmake/coral-board.cmake`](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/cmake/coral-board.cmake) and calling `coral_add_board_targets()` adds the targets `deploy`, `deploy-force` and `run`, and the test `deploy`.

- **`install(... DESTINATION .)`**: The files that `deploy` transfers. The destination is `/home/mendel/work/<project name>/` on the board
- **`RUN`**: The command that the `run` target runs in the destination directory. Configuring with `-DRUN_COMMAND='command'` runs another command instead. The value stays in the cache of the build directory; configuring again with `-URUN_COMMAND` returns to the app's command
- **`coral_add_board_test(name "command" "pattern")`**: A test that runs the command in the destination directory. It passes when the exit status is 0 and the output matches the pattern (a `grep -E` regular expression). It gets the label `board`
- **`add_test()`**: A test that runs on the host PC. The arm64 program runs in QEMU (user-mode emulation) in the container

## Build

Run the following commands from the repository root.

```bash
source apps/coral.sh    # once per shell
coral cmake -G Ninja -S apps/hello_world -B build/hello_world
coral cmake --build build/hello_world
```

## Deploy

Transfer the built binary to the Coral Dev Board.

```bash
coral cmake --build build/hello_world --target deploy
```

`deploy` transfers only the files whose contents (SHA-256) differ from the files on the board. When nothing has changed, it transfers nothing. To transfer all files again, use `--target deploy-force` (or `--force` when running [scripts/deploy.sh](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/scripts/deploy.sh) directly).

## Run

The `run` target runs the built program on the board. `run` runs `deploy` first, so the program runs after the build and the transfer.

```bash
coral cmake --build build/hello_world --target run
```

Pressing Ctrl-C also terminates the program on the board.

When the program runs successfully, it prints the following.

```
Hello from Coral Dev Board!
```

## Test

```bash
coral ctest --test-dir build/hello_world             # all tests
coral ctest --test-dir build/hello_world -LE board   # only the tests that do not use the board
```

There are three tests. `hello` runs the program in QEMU on the host PC. `hello-board` runs the program on the board. `deploy` runs before the tests that use the board and transfers the files.
