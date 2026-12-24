# Image Classification on the Edge TPU (C++)

`apps/edgetpu-classify/` is a sample that uses the Edge TPU from C++. It runs inference with the LiteRT C API (`libtensorflowlite_c.so.2`) and adds the Edge TPU to the interpreter as a delegate from libedgetpu (`edgetpu_c.h`). Both are shared libraries installed system-wide on the board.

The sample classifies an image with MobileNet V2 and prints the classes with the highest scores. With `--cpu`, it runs the same processing on the CPU (XNNPACK).

## Files

| File | Contents |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/edgetpu-classify/CMakeLists.txt) | Build, model download, deployment, ctest |
| [src/main.cc](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/src/main.cc) | Classification with the LiteRT C API and the Edge TPU or XNNPACK delegate |
| [src/image.h](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/src/image.h) / [image.cc](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/src/image.cc) | BMP reading and resizing (so that the app does not depend on an image library) |
| [cmake/coral-edgetpu.cmake](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/cmake/coral-edgetpu.cmake) | Shared CMake module for linking libedgetpu and LiteRT |

## Prerequisites

- Docker usable on the PC. The cross-compiler, CMake, Ninja and git are in the container (see [App Build Environment](../setup/getting_started.md#cross-compiler)). When the app is configured, `cmake/edgetpu-build.cmake` configures and builds the `edgetpu/` project in the same container. That project fetches its sources with git
- Internet access. The first configuration uses it to download the models and the test data, to create the Docker image, and to fetch the sources that the `edgetpu/` build uses (LiteRT and others)
- libedgetpu and the LiteRT C API installed on the board (install them with `edgetpu/install-board.sh`; see [LiteRT + PyCoral](../technical/litert_pycoral.md))

The following four packages are installed on the board.

| Package | Contents |
|---|---|
| `libedgetpu1-std` (or `-max`) | `libedgetpu.so.1` |
| `libedgetpu-dev` | `edgetpu.h` / `edgetpu_c.h` |
| `libtensorflowlite-c2` | `libtensorflowlite_c.so.2` (LiteRT v2.4.2 C API, with XNNPACK) |
| `libtensorflowlite-c-dev` | Headers of the C API and the XNNPACK delegate (`/usr/include/tflite/`) |

## Build

Run the following commands from the repository root.

```bash
source apps/coral.sh    # once per shell
coral cmake -G Ninja -S apps/edgetpu-classify -B build/edgetpu-classify
coral cmake --build build/edgetpu-classify
```

The first `coral cmake` run does the following two things automatically.

- It builds libedgetpu and LiteRT in `build/edgetpu/` and extracts the same `.deb` packages that are installed on the board into `build/edgetpu/sysroot/` (measured on 2026-12-24, this build took 3 minutes 52 seconds on a PC with 16 threads, with the sources already fetched; the time including fetching the sources and creating the Docker image has not been measured). The app links against the libraries in this sysroot.
- It downloads the models (`mobilenet_v2_1.0_224_quant_edgetpu.tflite`, and `mobilenet_v2_1.0_224_quant.tflite` for the CPU), the labels and a sample image from [google-coral/test_data](https://github.com/google-coral/test_data).

## Deploy and Run

```bash
coral cmake --build build/edgetpu-classify --target deploy  # transfer the executable, models and image to the board
coral cmake --build build/edgetpu-classify --target run     # classify on the Edge TPU
coral ctest --test-dir build/edgetpu-classify -V             # classify on the Edge TPU and the CPU
```

The following is an example of the output of `run`. Each `ms` line is the time of one inference (one call to `TfLiteInterpreterInvoke()`). The first inference includes writing the model to the Edge TPU. In this example, the first inference took longer than the later ones.

```
LiteRT 2.19.0
Edge TPU: /dev/apex_0 (PCIe), runtime BuildLabel(COMPILER=14.2.0,DATE=Dec 12 2026,TIME=03:49:56), RuntimeVersion(14)
13.50 ms
2.83 ms
2.80 ms
2.80 ms
2.80 ms
-------RESULTS--------
military uniform: 0.91406
suit, suit of clothes: 0.01172
racket, racquet: 0.00781
```

`LiteRT 2.19.0` is the value that the C API's `TfLiteVersion()` returns. The LiteRT v2.4.2 sources return this version number, which is inherited from TensorFlow.

The options for running the app directly on the board are as follows.

```
edgetpu_classify --model FILE --input FILE.bmp [--labels FILE] [--top_k N] [--count N] [--threads N] [--cpu]
```

## Using It in Your Own App

In `CMakeLists.txt`, include the shared CMake module and link `coral::edgetpu`. LiteRT (`coral::litert`) is linked along with it.

```cmake
cmake_minimum_required(VERSION 3.16)
project(my_app CXX)

include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-edgetpu.cmake)

add_executable(my_app src/main.cc)
target_link_libraries(my_app PRIVATE coral::edgetpu)
```

| Target | Contents |
|---|---|
| `coral::edgetpu` | `libedgetpu.so.1`, `edgetpu_c.h` / `edgetpu.h`. Also links `coral::litert` |
| `coral::litert` | `libtensorflowlite_c.so.2`, `tflite/c/c_api.h`, `tflite/delegates/xnnpack/xnnpack_delegate.h` |

The code flow is as follows (error handling is omitted).

```cpp
#include "edgetpu_c.h"
#include "tflite/c/c_api.h"

TfLiteModel* model = TfLiteModelCreateFromFile("model_edgetpu.tflite");

size_t n;
edgetpu_device* devices = edgetpu_list_devices(&n);
TfLiteDelegate* delegate = edgetpu_create_delegate(devices[0].type, devices[0].path, nullptr, 0);
edgetpu_free_devices(devices);

TfLiteInterpreterOptions* options = TfLiteInterpreterOptionsCreate();
TfLiteInterpreterOptionsAddDelegate(options, delegate);
TfLiteInterpreter* interpreter = TfLiteInterpreterCreate(model, options);
TfLiteInterpreterAllocateTensors(interpreter);

TfLiteTensorCopyFromBuffer(TfLiteInterpreterGetInputTensor(interpreter, 0), pixels, size);
TfLiteInterpreterInvoke(interpreter);
const TfLiteTensor* output = TfLiteInterpreterGetOutputTensor(interpreter, 0);

TfLiteInterpreterDelete(interpreter);  // delete it before the delegate
edgetpu_free_delegate(delegate);
TfLiteInterpreterOptionsDelete(options);
TfLiteModelDelete(model);
```

## How It Works

### Why LiteRT Is a Shared Library

libedgetpu exports only the Edge TPU device management and delegate functions (15 functions). It does not contain the interpreter, which loads models and runs the CPU operations. On the board, LiteRT was available only inside the Python wheel (`ai-edge-litert`). For this reason, the LiteRT C API is built as a shared library for C/C++ and installed system-wide as a `.deb`.

- **Use the C API**: the C++ API has no stable ABI, so it cannot be combined with a library of a different version. The C API stays compatible within 2.x. The SONAME is `libtensorflowlite_c.so.2`. The upstream build puts no version number in the SONAME, so this repository's build adds one ([edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt#L291-L306)).
- **Use the same version**: the C API library is built from the same LiteRT v2.4.2 sources that were used to build libedgetpu.
- **Headers**: the C API headers include each other with `tflite/...` paths. `edgetpu_c.h` includes `tensorflow/lite/c/common.h`. `libtensorflowlite-c-dev` installs the 16 required headers into `/usr/include/tflite/` and makes `/usr/include/tensorflow/lite` a symbolic link to `tflite`.

### The Sysroot

[coral-edgetpu.cmake](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/cmake/coral-edgetpu.cmake) defines the libraries and headers in `build/edgetpu/sysroot/` as the imported targets `coral::edgetpu` / `coral::litert`. The sysroot contains the board's `.deb` packages, extracted by [edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt#L308-L321). The app therefore links against the same libraries that are installed on the board.

When `coral cmake` configures the app, this module configures `build/edgetpu` (the first time only) and builds it, in the same container. This build does nothing when `build/edgetpu` is up to date. When `edgetpu/versions.env` or the patches have changed, the sources are also fetched again and built at this point.

### XNNPACK QU8 on the CPU

The Coral models are quantized to uint8. By default, the XNNPACK delegate does not handle uint8 operations. In that case, LiteRT's built-in kernels run the uint8 operations. In the measurement, inference with these kernels took longer than with XNNPACK with QU8 enabled ([Results](#results)). With `--cpu`, the app explicitly creates an XNNPACK delegate with `TFLITE_XNNPACK_DELEGATE_FLAG_QU8` set.

## Results { #results }

Measurement conditions: Coral Dev Board (Debian 13, kernel 7.3, LiteRT 2.4.2, libedgetpu max), MobileNet V2, input image `grace_hopper.bmp`. The inference time is the time of one call to `TfLiteInterpreterInvoke()` and does not include reading or resizing the image. The CPU rows were measured with 4 threads.

| Device | Inference time | Top class and score |
|---|---|---|
| Edge TPU | 2.79 ms | military uniform 0.914 |
| CPU (XNNPACK with QU8) | 23.0 ms | military uniform 0.914 |
| CPU (without QU8) | 38.0 ms | military uniform 0.883 |

The inference times on the Edge TPU and on the CPU (XNNPACK with QU8) were close to the values measured with `benchmark_model` (Edge TPU 2.90 ms, CPU 23.05 ms; see [LiteRT Benchmark](litert_benchmark.md)).

## Limitations

- The input image must be an uncompressed 24-bit or 32-bit BMP. The app resizes the image to the model's input size without preserving the aspect ratio.
- The app supports only classification models with uint8 input and output.
