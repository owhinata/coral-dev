# Image Classification on the Edge TPU (C++)

`apps/edgetpu-classify/` is an example of using the Edge TPU from C++. It runs inference with LiteRT's C API (`libtensorflowlite_c.so.2`) and adds the Edge TPU as a delegate from libedgetpu (`edgetpu_c.h`). Both are the shared libraries installed system-wide on the board.

It classifies an image with MobileNet V2 and prints the top classes. With `--cpu` the same runs on the CPU (XNNPACK).

## Files

| File | Contents |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/CMakeLists.txt) | Build, model download, deploy, ctest |
| [src/main.cc](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/src/main.cc) | Classification with LiteRT's C API and the Edge TPU / XNNPACK delegates |
| [src/image.h](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/src/image.h) / [image.cc](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/src/image.cc) | BMP reading and resizing (no image library needed) |
| [cmake/coral-edgetpu.cmake](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/cmake/coral-edgetpu.cmake) | Shared module for linking libedgetpu and LiteRT |

## Prerequisites

- Docker on the PC (the cross-compiler runs inside an image; see [Cross-Compiler](../setup/getting_started.md#cross-compiler))
- libedgetpu and LiteRT's C API installed on the board (`edgetpu/install-board.sh`; see [LiteRT + PyCoral](../technical/litert_pycoral.md))

These four packages go onto the board:

| Package | Contents |
|---|---|
| `libedgetpu1-std` (or `-max`) | `libedgetpu.so.1` |
| `libedgetpu-dev` | `edgetpu.h` / `edgetpu_c.h` |
| `libtensorflowlite-c2` | `libtensorflowlite_c.so.2` (LiteRT v2.4.2 C API, with XNNPACK) |
| `libtensorflowlite-c-dev` | Headers of the C API and the XNNPACK delegate (`/usr/include/tflite/`) |

## Build

Run from the repository root.

```bash
cmake -G Ninja -B build/edgetpu-classify -S apps/edgetpu-classify \
    -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
cmake --build build/edgetpu-classify
```

The first `cmake` run does two things on its own:

- It builds libedgetpu and LiteRT in `build/edgetpu/` and unpacks the same `.deb` packages that go onto the board into `build/edgetpu/sysroot/` (ten minutes or more the first time). The app links against the libraries in there.
- It downloads the models (`mobilenet_v2_1.0_224_quant_edgetpu.tflite`, and `mobilenet_v2_1.0_224_quant.tflite` for the CPU), the labels and a sample image from [google-coral/test_data](https://github.com/google-coral/test_data).

## Deploy and Run

```bash
cmake --build build/edgetpu-classify --target deploy  # executable, models and image to the board
cmake --build build/edgetpu-classify --target run     # classify on the Edge TPU
cd build/edgetpu-classify && ctest -V                 # classify on the Edge TPU and the CPU
```

Example output of `run`. The first inference is slower because the model is written to the Edge TPU.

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

`LiteRT 2.19.0` is what the C API's `TfLiteVersion()` returns: the LiteRT v2.4.2 sources report this number inherited from TensorFlow.

Options when running it on the board directly:

```
edgetpu_classify --model FILE --input FILE.bmp [--labels FILE] [--top_k N] [--count N] [--threads N] [--cpu]
```

## Using It in Your Own App

Include the shared module in `CMakeLists.txt` and link `coral::edgetpu`. LiteRT (`coral::litert`) comes along.

```cmake
cmake_minimum_required(VERSION 3.16)
project(my_app CXX)

include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-edgetpu.cmake)

add_executable(my_app src/main.cc)
target_link_libraries(my_app PRIVATE coral::edgetpu)
```

| Target | Contents |
|---|---|
| `coral::edgetpu` | `libedgetpu.so.1`, `edgetpu_c.h` / `edgetpu.h`. Includes `coral::litert` |
| `coral::litert` | `libtensorflowlite_c.so.2`, `tflite/c/c_api.h`, `tflite/delegates/xnnpack/xnnpack_delegate.h` |

The code goes like this (error handling left out):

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

TfLiteInterpreterDelete(interpreter);  // before the delegate
edgetpu_free_delegate(delegate);
TfLiteInterpreterOptionsDelete(options);
TfLiteModelDelete(model);
```

## How It Works

### Why LiteRT Is a Shared Library

libedgetpu exports only the device handling and delegate functions of the Edge TPU (15 of them). The interpreter, which loads models and runs the CPU ops, is not in it. On the board LiteRT exists only inside the Python wheel (`ai-edge-litert`), so LiteRT's C API is built as a shared library for C/C++ and installed system-wide as a `.deb`.

- **The C API**: the C++ API has no stable ABI and breaks when combined with a library of another version. The C API stays compatible within 2.x. The soname is `libtensorflowlite_c.so.2` (the upstream build has no version in it, so one is added: [edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt#L282-L297)).
- **Same version**: it is built from the same LiteRT v2.4.2 sources as libedgetpu.
- **Headers**: the C API headers include each other as `tflite/...`, and `edgetpu_c.h` includes `tensorflow/lite/c/common.h`. `libtensorflowlite-c-dev` puts the 16 headers needed into `/usr/include/tflite/` and makes `/usr/include/tensorflow/lite` a symbolic link to `tflite`.

### The Sysroot

[coral-edgetpu.cmake](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/cmake/coral-edgetpu.cmake) defines the libraries and headers in `build/edgetpu/sysroot/` as `coral::edgetpu` / `coral::litert`. The sysroot holds the board's `.deb` packages unpacked by [edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt#L299-L312), so the app links against the same libraries that get installed on the board.

When the app is configured, `cmake` configures `build/edgetpu` (the first time only) and builds it, which does nothing when it is up to date. Changes to `edgetpu/versions.env` or the patches are fetched and built at that point too.

### XNNPACK QU8 on the CPU

The Coral models are quantized to uint8. By default the XNNPACK delegate does not take uint8 ops, and LiteRT's own, slower kernels compute them. With `--cpu` the app creates an XNNPACK delegate with `TFLITE_XNNPACK_DELEGATE_FLAG_QU8`.

## Results

One inference on `grace_hopper.bmp` on the Coral Dev Board (Debian 13, kernel 7.3, LiteRT 2.4.2, libedgetpu max). The CPU uses 4 threads.

| Device | Inference time | Top class |
|---|---|---|
| Edge TPU | 2.79 ms | military uniform 0.914 |
| CPU (XNNPACK with QU8) | 23.0 ms | military uniform 0.914 |
| CPU (without QU8) | 38.0 ms | military uniform 0.883 |

These match `benchmark_model` (Edge TPU 2.90 ms, CPU 23.05 ms; see [LiteRT Benchmark](litert_benchmark.md)).

## Limitations

- Input images must be uncompressed 24- or 32-bit BMP. They are resized to the model input without keeping the aspect ratio.
- Only classification models with uint8 input and output are handled.
