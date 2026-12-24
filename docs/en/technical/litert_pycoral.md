# PyCoral on LiteRT and Python 3.13

This page gives the steps for using the Edge TPU from the system Python 3.13 and LiteRT (`ai-edge-litert`) on a Coral Dev Board migrated to Debian 13, and records how this environment was set up. libedgetpu and PyCoral are cross-built against the LiteRT sources. libedgetpu is installed system-wide on the board, and PyCoral is installed in a venv on the board.

At the time of the [Debian 13 migration](debian13_migration.md), the board used a Python 3.7 environment copied from Mendel (`~/.venvs/pycoral`). That environment was replaced by the one on this page and removed.

## Components

| Component | Version | Source |
|---|---|---|
| Python | 3.13.5 | Debian 13 system Python |
| LiteRT runtime | `ai-edge-litert` 2.4.1 | PyPI |
| LiteRT sources | v2.4.2 | [google-ai-edge/LiteRT](https://github.com/google-ai-edge/LiteRT) |
| LiteRT C API (for C/C++ apps) | `libtensorflowlite_c.so.2` (built from v2.4.2, with XNNPACK) | Same as above |
| libedgetpu | 16.0 (built for LiteRT v2.4.2) | [feranick/libedgetpu](https://github.com/feranick/libedgetpu) |
| PyCoral | 2.0.3 (built for cp313) | [feranick/pycoral](https://github.com/feranick/pycoral), [feranick/libcoral](https://github.com/feranick/libcoral) |
| Kernel drivers | gasket / apex | The drivers from the [mainline kernel port](linux_mainline_port.md) |

TensorFlow Lite was renamed LiteRT, and the Python runtime changed from `tflite-runtime` to `ai-edge-litert`. Google's official libedgetpu and PyCoral have not been updated since their 2021 versions for TensorFlow Lite 2.5 / Python 3.9. This setup therefore uses the community-maintained feranick forks as its base. The pinned commits are listed in [versions.env](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/versions.env).

The latest version of `ai-edge-litert` on PyPI is 2.4.1. LiteRT v2.4.1 and v2.4.2 differ only in the parts related to Android and options. The runtime itself, under `tflite/`, is identical, so the wheel from PyPI is combined with binaries built from the v2.4.2 sources.

## Prerequisites

- Docker is usable on the PC. The compilers, git, CMake and Ninja are in the container. Fetching the sources and building need network access.
- The board boots Debian 13 with the mainline kernel 7.3.0-imx-coral+, and a regular user can use `/dev/apex_0`.
- The board can reach the internet (pip is used).
- The board's sudo password (used to install the `.deb` packages).

## Build { #build }

[edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt) is built in the same container as the apps ([App Build Environment](../setup/getting_started.md#cross-compiler)). Run the following commands from the repository root. The build artifacts are written to `build/edgetpu/dist/`.

```bash
source apps/coral.sh    # once per shell
coral cmake -G Ninja -S edgetpu -B build/edgetpu
coral cmake --build build/edgetpu
```

The `coral cmake` configure step and `coral cmake --build` do the following.

| Stage | Action |
|---|---|
| Configure | Fetches the sources at the commits pinned in `versions.env` into `edgetpu/src/` and applies the patches (it fetches them again only when a pinned commit or a patch changes). Builds the flatc used during the build. |
| Build | Builds LiteRT (with XNNPACK) once. With that LiteRT, builds `libedgetpu.so.1` (std / max), `_pywrap_coral`, and the shared library of LiteRT's C API, `libtensorflowlite_c.so.2`. |
| Build (`packages`) | Creates the `.deb` packages and the PyCoral wheels. Unpacks the `.deb` packages to be installed on the board into `build/edgetpu/sysroot/`, for linking C/C++ apps. |

CMake, the compilers, flatc, and the creation of the `.deb` packages and wheels all run in the container of the `coral` command (the Docker image `coral-rootfs-builder`, Debian trixie with the arm64 cross-compiler). flatc runs on the PC during the build, so it is built with the x86-64 compiler of the container. LiteRT's `benchmark_model` is not built by default. The build of `apps/litert-benchmark` builds it with `--target benchmark` ([LiteRT Benchmark](../development/litert_benchmark.md)).

The build outputs the following files.

| File | Contents |
|---|---|
| `pycoral-2.0.3+litert2.4.2.std-cp313-cp313-linux_aarch64.whl` | PyCoral, bundling `libedgetpu.so.1` (std) |
| `pycoral-2.0.3+litert2.4.2.max-cp313-cp313-linux_aarch64.whl` | PyCoral, bundling `libedgetpu.so.1` (max) |
| `libedgetpu1-std_16.0litert2.4.2-1_arm64.deb` | libedgetpu (the variant that reduces the operating frequency over USB) |
| `libedgetpu1-max_16.0litert2.4.2-1_arm64.deb` | libedgetpu (the variant that runs at the maximum frequency over USB too) |
| `libedgetpu-dev_16.0litert2.4.2-1_arm64.deb` | `edgetpu.h` / `edgetpu_c.h` |
| `libtensorflowlite-c2_2.4.2-1_arm64.deb` | LiteRT's C API (`libtensorflowlite_c.so.2`) |
| `libtensorflowlite-c-dev_2.4.2-1_arm64.deb` | Headers of the C API and the XNNPACK delegate (`/usr/include/tflite/`) |

The std and max variants differ only in the operating frequency of the USB Accelerator. The Edge TPU on the Dev Board is connected over PCIe, so it behaves the same with either variant. The std and max wheels differ only in the bundled `libedgetpu.so.1`. The end of the version string (`.std` / `.max`) shows which variant a wheel is.

## Install on the board

```bash
edgetpu/install-board.sh
```

[install-board.sh](https://github.com/owhinata/coral-dev/blob/03e24389b14508e944487e8b1e14cd19757d7fc4/edgetpu/install-board.sh) transfers the `.deb` packages and the wheel to the board, and then does the following. Enter the sudo password in the terminal (you can also set it in the `CORAL_SUDO_PASSWORD` environment variable).

1. Installs `libedgetpu1-std` (`libedgetpu1-max` with `--variant max`), `libedgetpu-dev` and LiteRT's C API (`libtensorflowlite-c2`, `libtensorflowlite-c-dev`) system-wide with `dpkg -i`.
2. Creates the venv `~/.litert` (when `ensurepip` is missing, it installs pip with `get-pip.py`).
3. Installs Pillow, `opencv-python-headless` and the PyCoral wheel with pip (`ai-edge-litert` is installed as a dependency of the wheel).
4. Checks that the modules can be imported and that the Edge TPU is detected.

`edgetpu/install-board.sh --venv-only` skips step 1. The wheel bundles `libedgetpu.so.1`, so PyCoral can be used without root access.

When the installation succeeds, it prints the following.

```text
python 3.13.5 numpy 2.5.5 Pillow 13.0.0
ai-edge-litert 2.4.1 pycoral 2.0.3
edgetpu runtime: BuildLabel(COMPILER=14.2.0,DATE=Dec 12 2026,TIME=03:49:53), RuntimeVersion(14)
edgetpu devices: [{'type': 'pci', 'path': '/dev/apex_0'}]
```

## Switching between std and max { #std-max }

The default is the std variant. To run a Coral USB Accelerator at the maximum frequency, switch to the max variant.

```bash
edgetpu/install-board.sh --variant max --accept-max-warning   # switch to the max variant
edgetpu/install-board.sh                                      # switch back to the std variant
```

The script replaces both the `.deb` package and the wheel with the same variant. `libedgetpu1-std` and `libedgetpu1-max` cannot be installed at the same time. The script therefore removes the other variant and `libedgetpu-dev`, and then installs the selected variant and `libedgetpu-dev`. PyCoral uses the library bundled in the wheel, so replacing only the `.deb` package does not change the inference speed with PyCoral.

!!! warning "The USB Accelerator gets hot with the max variant"

    The `libedgetpu1-max` package asks you to accept the following warning. The USB Accelerator may heat up, depending on the workload and the operating frequency. Touching the metal part after it has operated for an extended time may cause discomfort or skin burns. At the maximum frequency, operate it at an ambient temperature of 25 °C or less (35 °C or less with the std variant).

    With `--variant max` alone, the script prints this warning and exits without changing anything. With `--accept-max-warning` as well, the script treats the warning as read. It also passes the same answer to the package's confirmation.

The following table shows the inference times measured on the built-in Edge TPU and on a USB Accelerator connected to the USB-A port of the Coral Dev Board. Each value is the median of 100 inferences. The model outputs were the same in every combination.

| Model | Built-in Edge TPU (PCIe) | USB, std | USB, max |
|---|---|---|---|
| MobileNet V2 (bird classification) | 2.90 ms | 4.47 ms | 2.95 ms |
| SSD MobileNet V2 (object detection) | 11.75 ms | 17.37 ms | 13.98 ms |

`rootfs/build.sh`, which creates the Debian rootfs, also takes the variant as an argument (`rootfs/build.sh max --accept-max-warning`; see [Debian 13 migration](debian13_migration.md#rootfs)).

## Usage

```bash
source ~/.litert/bin/activate
cd ~/work/pycoral-examples
python classify_image.py -m mobilenet_v2_1.0_224_inat_bird_quant_edgetpu.tflite \
    -l inat_bird_labels.txt -i parrot.jpg
```

The PyCoral API can be used without changes. To load the delegate directly from LiteRT without PyCoral, specify the path of the library bundled in the wheel.

```python
import os
import pycoral.pybind
from ai_edge_litert.interpreter import Interpreter, load_delegate

lib = os.path.join(os.path.dirname(pycoral.pybind.__file__), "libedgetpu.so.1")
interpreter = Interpreter(model_path="model_edgetpu.tflite",
                          experimental_delegates=[load_delegate(lib)])
```

When the `.deb` packages are installed system-wide, specifying only the name, as in `load_delegate("libedgetpu.so.1")`, loads a library from the same build. C/C++ apps use LiteRT's C API (`libtensorflowlite_c.so.2`) and `edgetpu_c.h` ([Image Classification on the Edge TPU (C++)](../development/edgetpu_classify.md)).

## Verification results

These are the results of running the [PyCoral API Examples](../development/pycoral_examples.md) in the new environment. "2nd" is the time of the second `interpreter.invoke()` call (the time of the first call includes loading the model to the Edge TPU).

| Example | Result |
|---|---|
| `classify_image.py` | Scarlet Macaw 0.78516, 2nd 2.83 ms |
| `detect_image.py` | tie 0.840 / person 0.805, 2nd 10.91 ms |
| `semantic_segmentation.py` | 2nd 86.32 ms |
| `movenet_pose_estimation.py` | Printed the keypoints |
| `small_object_detection.py` | Printed the detection results |
| `imprinting_learning.py` | Top-1 98 % |
| `backprop_last_layer.py` | Test accuracy 89.37 % |
| `edgetpu.run_inference()` | Returned the same result as `interpreter.invoke()` |
| `load_delegate("libedgetpu.so.1")` (system `.deb`) | Loaded `/usr/lib/aarch64-linux-gnu/libedgetpu.so.1.0`; the result was Scarlet Macaw 0.78516 |

In the Python 3.7 environment, before it was replaced, the same `classify_image.py` returned a score of 0.75781, and the second inference took 2.84 ms. The cause of the score difference has not been identified.

!!! note "Pipelined inference"
    An Inception v3 split into two segments, run through `PipelinedModelRunner` on a single Edge TPU, returned a correct output for the first frame and all-zero outputs from the second frame on. The Python 3.7 environment, before it was replaced, gave the same result.

    The cause is not `PipelinedModelRunner`. It is that the segments of a segmented model share one Edge TPU. Calling `invoke()` on the two segments alternately, without `PipelinedModelRunner`, reproduced the same behavior.

    - The segments that `edgetpu_compiler --num_segments` outputs have the same parameter-caching token (it was `0xcb25777a4375d7ef` for both segments of the tested model). Their cached parameters were 5.8 MB and 7.6 MB.
    - libedgetpu assumes that the parameters of models with the same token can be stored in the Edge TPU cache together. It [clears its record of the cache only when the token changes](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/driver.cc#L374-L378). It [does not transfer the parameters of a model again](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/driver.cc#L401-L416) once they are stored in the cache.
    - As a result, after the parameters of the second segment are stored in the cache, the first segment still runs without its parameters being transferred again. The output of the first segment was then incorrect (the number of non-zero elements changed from 32039 to 85865). The second segment, with that output as its input, returned all zeros. The presumed cause is that the parameters of the two segments overlap in the cache, but the cache layout has not been verified.
    - Running a model with a different token once between the segments, to make libedgetpu clear its record of the cache, gave correct results for every frame (the parameters are then transferred every time, so the time per segment increased from about 21 ms / 14 ms to about 35 ms / 32 ms).

    A segmented model is meant to be used with one Edge TPU assigned to each segment. The PyCoral example `model_pipelining_classify_image.py` also raises an error when there are fewer Edge TPUs than segments. A Coral Dev Board on its own, with one Edge TPU, therefore cannot run a segmented model as a pipeline. A model that is not segmented, run through `PipelinedModelRunner` as a single segment, returned correct results for every frame.

    With a second Edge TPU, a Coral USB Accelerator connected to the USB-A port, the segmented model ran as a pipeline. With the first segment assigned to `pci:0` and the second segment to `usb:0`, `PipelinedModelRunner` returned correct results for all 20 frames (28.8 ms per frame). On its own, the USB Accelerator ran the bird classification model in 4.5 to 4.7 ms from the second inference on (2.8 ms on the built-in Edge TPU; the libedgetpu bundled in the wheel was the `std` variant; see [Switching between std and max](#std-max) for the values with the `max` variant). To use the USB-A port on the mainline kernel, the DTB must have `snps,dis_u3_susphy_quirk` added to `&usb_dwc3_1`.

    Separately, with the feranick fork of libcoral unmodified, passing an interpreter without the Edge TPU delegate (a CPU model) to `PipelinedModelRunner` causes a segmentation fault inside the constructor. Whether XNNPACK is enabled makes no difference.

    The cause is that the constructor of `SegmentRunner` in libcoral gets the Edge TPU context from the interpreter and [dereferences it without checking for null](https://github.com/feranick/libcoral/blob/4e721ac1e0c983b8b8eaffb68093869452c6ecc6/coral/pipeline/internal/segment_runner.h#L80-L86). For an interpreter without the Edge TPU delegate, this context is null. The google-coral version of libcoral has the same code. [libcoral.patch](https://github.com/owhinata/coral-dev/blob/bb040638fcae17a26025d274faa2c7fd4761fc67/edgetpu/patches/libcoral.patch) adds a null check at this one place. With the wheel built in this repository, a CPU model also returned correct results for every frame. The results for an Edge TPU model did not change.

## How it works

### Include path mapping

The LiteRT sources include `tflite/...`. libedgetpu, libcoral and pycoral, however, include `tensorflow/lite/...`, the path from when the code was part of TensorFlow. The build creates a [symbolic link](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt#L113-L115) `tensorflow/lite -> LiteRT/tflite` in the build directory, so they build without changes to the C++ sources.

### Why PyCoral and LiteRT versions must match

The PyCoral native extension [`_pywrap_coral`](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt#L246-L282) receives the pointer to the `tflite::Interpreter` that `ai-edge-litert` created (`interpreter._native_handle()`). It then operates on that object with the LiteRT code that is statically linked into `_pywrap_coral`. The `ai-edge-litert` wheel does not export the TFLite C++ symbols, so dynamic linking is not possible. The memory layout of the classes must be the same on both sides, so the extension is built from the LiteRT sources of the same version as the wheel. When you update `ai-edge-litert`, also change the LiteRT version in `versions.env` and rebuild.

A Python extension module is linked with unresolved symbols allowed. The build therefore [checks for unresolved symbols after the build](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt#L284-L289).

### Bundled libedgetpu

The wheel bundles `pycoral/pybind/libedgetpu.so.1`. `_pywrap_coral` loads this library through `RUNPATH=$ORIGIN`. A patch makes PyCoral [prefer the bundled library](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/patches/pycoral.patch#L25-L32). As a result, PyCoral in the venv does not depend on the version of libedgetpu installed system-wide. When it is installed with `--venv-only`, it can be used without root access.

### Changes to the feranick forks

Only the following three patches are applied.

| Patch | Change |
|---|---|
| [pycoral.patch](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/patches/pycoral.patch) | Imports `ai_edge_litert` before `tflite_runtime`, prefers the bundled libedgetpu, and changes the dependency to `ai-edge-litert` |
| [libedgetpu.patch](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/patches/libedgetpu.patch) | Changes the Debian package version and a dependency (`libgcc1` → `libgcc-s1`) |
| [libcoral.patch](https://github.com/owhinata/coral-dev/blob/bb040638fcae17a26025d274faa2c7fd4761fc67/edgetpu/patches/libcoral.patch) | Adds a null check so that `PipelinedModelRunner` does not crash on an interpreter without the Edge TPU delegate |

The feranick forks fetch the TensorFlow repository with Bazel and build against it. This repository instead uses a [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt) based on LiteRT's CMake build. The list of libedgetpu source files is the same as in `makefile_build/Makefile` of the feranick fork.

## Limitations

- `edgetpu_compiler`, which generates models for the Edge TPU, has not been updated since version 16.0 in 2021. A newer runtime does not add operations that can run on the Edge TPU.
- When this page was written, XNNPACK was disabled in the LiteRT that is statically linked into PyCoral. CPU execution used the XNNPACK delegate included in `ai-edge-litert`. Now the LiteRT that is statically linked into PyCoral is also built with XNNPACK ([Build](#build)). Which XNNPACK delegate CPU execution uses in the current build has not been verified.
