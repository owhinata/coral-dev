# CoreMark

[CoreMark](https://github.com/eembc/coremark) is a CPU benchmark provided by EEMBC. `apps/coremark/` fetches the upstream source automatically with CMake FetchContent. It has **no custom source files** and builds with only a CMakeLists.txt.

## Prerequisites

- Docker (the cross-compiler runs inside a Docker image; see [Cross-Compiler](../setup/getting_started.md#cross-compiler))
- Host OS: x86_64 Linux
- CMake 3.16 or later, git (to fetch the CoreMark source) and Ninja (used by the build commands on this page) installed on the host PC
- Internet access (used the first time, when FetchContent downloads the source and when the Docker image is created)

## Design

### Why the posix/ port

The upstream CoreMark `posix/` port runs with the following settings.

- `USE_CLOCK=0`, `HAS_TIME_H=1`: the port uses `clock_gettime(CLOCK_REALTIME)` for timing.
- `SEED_METHOD=SEED_ARG`: the port takes the seeds from command-line arguments (and selects them automatically when there are no arguments).
- `MEM_METHOD=MEM_MALLOC`: the port allocates memory from the standard heap.

On the Coral Dev Board's Debian 13 (glibc), the port runs with these settings unchanged.

### Why no custom source files are needed

- `CORETIMETYPE` is used only inside `core_portme.c` (`core_main.c` uses `CORE_TICKS`=`clock_t`).
- The posix port's `core_portme.c` works as it is.
- Configuration differences (ITERATIONS and so on) can be set with runtime arguments or CMake `-D`.
- CMake defines only `FLAGS_STR` (the upstream Makefile also passes it with `-D`).

### -O2 optimization

The build specifies `-O2` explicitly to produce meaningful benchmark results. `FLAGS_STR` is defined with the same value, so the CoreMark report shows `-O2` as the compiler flags.

## CMakeLists.txt

**`apps/coremark/CMakeLists.txt`**:

```cmake
cmake_minimum_required(VERSION 3.16)
project(coremark C)

# --- Fetch upstream CoreMark source ---
include(FetchContent)
FetchContent_Declare(
    coremark_src
    GIT_REPOSITORY https://github.com/eembc/coremark.git
    GIT_TAG        main
    GIT_SHALLOW    TRUE
)
FetchContent_GetProperties(coremark_src)
if(NOT coremark_src_POPULATED)
    FetchContent_Populate(coremark_src)
endif()

# --- Build the CoreMark benchmark ---
add_executable(coremark
    ${coremark_src_SOURCE_DIR}/core_list_join.c
    ${coremark_src_SOURCE_DIR}/core_main.c
    ${coremark_src_SOURCE_DIR}/core_matrix.c
    ${coremark_src_SOURCE_DIR}/core_state.c
    ${coremark_src_SOURCE_DIR}/core_util.c
    ${coremark_src_SOURCE_DIR}/posix/core_portme.c
)

target_include_directories(coremark PRIVATE
    ${coremark_src_SOURCE_DIR}
    ${coremark_src_SOURCE_DIR}/posix
)

# Benchmark-meaningful optimization
target_compile_options(coremark PRIVATE -O2)

# Suppress -Werror from toolchain for upstream code
target_compile_options(coremark PRIVATE -Wno-error)

# FLAGS_STR: required by posix/core_portme.h for benchmark report output
target_compile_definitions(coremark PRIVATE "FLAGS_STR=\"-O2\"")

# Deploy / Run
include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-deploy.cmake)

coral_add_deploy_target(
    DEPLOY_DIR /home/mendel/work/coremark
    DEPENDS coremark
    FILES "$<TARGET_FILE:coremark>:coremark"
)

coral_add_run_target(
    COMMAND /home/mendel/work/coremark/coremark
)
```

FetchContent downloads the CoreMark source automatically when CMake configures the project, so you do not need to place the source manually. The build compiles the 5 core files and `posix/core_portme.c` from the source extracted into `coremark_src_SOURCE_DIR`.

## Build

Run the following commands from the repository root directory.

```bash
cmake -G Ninja -B build/coremark -S apps/coremark \
    -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
cmake --build build/coremark
```

### Verify the generated ELF

```bash
file build/coremark/coremark
```

The command prints output like the following.

```
coremark: ELF 64-bit LSB pie executable, ARM aarch64, version 1 (SYSV), dynamically linked, ...
```

## Deploy and Run

Use the CMake `deploy` and `run` targets to transfer the binary to the board and run it.

```bash
cmake --build build/coremark --target deploy
cmake --build build/coremark --target run
```

Example output from a run on the board:

```
2K performance run parameters for coremark.
CoreMark Size    : 666
Total ticks      : 12017
Total time (secs): 12.017000
Iterations/Sec   : 4992.926687
Iterations       : 60000
Compiler version : GCC14.2.0
Compiler flags   : -O2
Memory location  : Please put data memory location here
		(e.g. code in flash, data on heap etc)
seedcrc          : 0xe9f5
[0]crclist       : 0xe714
[0]crcmatrix     : 0x1fd7
[0]crcstate      : 0x8e3a
[0]crcfinal      : 0xbd59
Correct operation validated. See README.md for run and reporting rules.
CoreMark 1.0 : 4992.926687 / GCC14.2.0 -O2 / Heap
```

## Runtime Options

When run without arguments, CoreMark uses the default settings (ITERATIONS determined automatically, SEED selected automatically).

```
coremark <seed1> <seed2> <seed3> <iterations>
```

| Argument | Description | Default |
|----------|-------------|---------|
| seed1, seed2, seed3 | Benchmark input seeds | Selected automatically (validation/performance/profile) |
| iterations | Number of iterations | Determined automatically (a value that makes the run take at least 10 seconds) |

The following example runs CoreMark with 50000 iterations.

```bash
scripts/run.sh '/home/mendel/work/coremark/coremark 0 0 0x66 50000'
```

---

## CMake Targets { #cmake-targets }

### Configuration

```bash
cmake -G Ninja -B build/coremark -S apps/coremark \
    -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
```

### Target List

| Target | Command | Description |
|--------|---------|-------------|
| (default target) | `cmake --build build/coremark` | Build the C binary |
| `deploy` | `cmake --build build/coremark --target deploy` | Build, then transfer to the board (only the files that differ from the board's copy) |
| `deploy-force` | `cmake --build build/coremark --target deploy-force` | Build, then transfer every file |
| `run` | `cmake --build build/coremark --target run` | Run `deploy`, then run the binary on the board |

### Connection Settings

Change the connection target with CMake cache variables.

| Variable | Default | Description |
|----------|---------|-------------|
| `CORAL_IP` | empty (auto-detected with mdt) | IP address of the Coral Dev Board |

## Future Extensions

### Multi-threaded support

To run CoreMark with multiple threads, make the following changes.

1. Copy the upstream `posix/core_portme.c` to `apps/coremark/src/core_portme.c`.
2. Change the source path in CMakeLists.txt to `src/core_portme.c`.
3. Add `-DMULTITHREAD=4 -DUSE_PTHREAD=1` in CMake, and add `pthread` to `target_link_libraries`.
