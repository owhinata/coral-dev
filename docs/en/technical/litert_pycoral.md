# PyCoral on LiteRT and Python 3.13

This records how the Coral Dev Board running Debian 13 was set up to use the Edge TPU from the system Python 3.13 and LiteRT (`ai-edge-litert`). libedgetpu and PyCoral are cross-built against the LiteRT sources; libedgetpu is installed system-wide and PyCoral into a venv on the board.

The Python 3.7 environment copied from Mendel (`~/.venvs/pycoral`), in use at the time of the [Debian 13 migration](debian13_migration.md), was replaced by this one and removed.

## Components

| Component | Version | Source |
|---|---|---|
| Python | 3.13.5 | Debian 13 system Python |
| LiteRT runtime | `ai-edge-litert` 2.4.1 | PyPI |
| LiteRT sources | v2.4.2 | [google-ai-edge/LiteRT](https://github.com/google-ai-edge/LiteRT) |
| LiteRT C API (for C/C++ apps) | `libtensorflowlite_c.so.2` (built from v2.4.2, with XNNPACK) | Same as above |
| libedgetpu | 16.0 (built for LiteRT v2.4.2) | [feranick/libedgetpu](https://github.com/feranick/libedgetpu) |
| PyCoral | 2.0.3 (built for cp313) | [feranick/pycoral](https://github.com/feranick/pycoral), [feranick/libcoral](https://github.com/feranick/libcoral) |
| Kernel drivers | gasket / apex | From the [mainline kernel port](linux_mainline_port.md) |

TensorFlow Lite was renamed LiteRT, and the Python runtime moved from `tflite-runtime` to `ai-edge-litert`. Google's official libedgetpu and PyCoral stopped at TensorFlow Lite 2.5 / Python 3.9 in 2021, so this setup starts from the community-maintained feranick forks. The pinned commits are in [versions.env](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/versions.env).

The latest `ai-edge-litert` on PyPI is 2.4.1. LiteRT v2.4.1 and v2.4.2 differ only in Android and option handling; the runtime under `tflite/` is identical, so the wheel is combined with binaries built from the v2.4.2 sources.

## Prerequisites

- Docker and git on the PC. Fetching sources and building need network access.
- The board boots Debian 13 with mainline 7.3.0-imx-coral+, and a normal user can use `/dev/apex_0`.
- The board can reach the internet (pip is used).
- The board's sudo password (used to install the `.deb` packages).

## Build

[edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt) is built with the same toolchain as the apps (see [Cross-Compiler](../setup/getting_started.md#cross-compiler)). Run from the repository root. Artifacts are written to `build/edgetpu/dist/`.

```bash
cmake -G Ninja -B build/edgetpu -S edgetpu -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
cmake --build build/edgetpu
```

Configuring and building do the following:

| Stage | Action |
|---|---|
| Configure | Create the `coral-edgetpu-builder` Docker image (Debian trixie with the arm64 cross compiler) if it is missing. Fetch the sources at the commits pinned in `versions.env` into `edgetpu/src/` and apply the patches (fetched again only when a pinned commit or a patch changes). Build the flatc used during the build |
| Build | Build LiteRT (with XNNPACK) once, and with it `libedgetpu.so.1` (std / max), `_pywrap_coral`, and LiteRT's C API as the shared library `libtensorflowlite_c.so.2` |
| Build (`packages`) | Create the `.deb` packages and the PyCoral wheels. Unpack the `.deb` packages for the board into `build/edgetpu/sysroot/`, for linking C/C++ apps |

The compilers, flatc, and the packaging all run in the builder container (`cmake/docker/`). LiteRT's `benchmark_model` is not built by default: `apps/litert-benchmark` builds it with `--target benchmark` when it is configured (see [LiteRT Benchmark](../development/litert_benchmark.md)).

The output files are:

| File | Contents |
|---|---|
| `pycoral-2.0.3+litert2.4.2.std-cp313-cp313-linux_aarch64.whl` | PyCoral, bundling `libedgetpu.so.1` (std) |
| `pycoral-2.0.3+litert2.4.2.max-cp313-cp313-linux_aarch64.whl` | PyCoral, bundling `libedgetpu.so.1` (max) |
| `libedgetpu1-std_16.0litert2.4.2-1_arm64.deb` | libedgetpu (reduced operating frequency over USB) |
| `libedgetpu1-max_16.0litert2.4.2-1_arm64.deb` | libedgetpu (maximum operating frequency over USB) |
| `libedgetpu-dev_16.0litert2.4.2-1_arm64.deb` | `edgetpu.h` / `edgetpu_c.h` |
| `libtensorflowlite-c2_2.4.2-1_arm64.deb` | LiteRT's C API (`libtensorflowlite_c.so.2`) |
| `libtensorflowlite-c-dev_2.4.2-1_arm64.deb` | Headers of the C API and the XNNPACK delegate (`/usr/include/tflite/`) |

std and max differ only in the operating frequency of the USB Accelerator. The Edge TPU on the Dev Board is attached over PCIe, so both behave the same there. The two wheels differ only in the bundled `libedgetpu.so.1`; the version string ends in `.std` or `.max`.

## Install on the board

```bash
edgetpu/install-board.sh
```

[install-board.sh](https://github.com/owhinata/coral-dev/blob/03e24389b14508e944487e8b1e14cd19757d7fc4/edgetpu/install-board.sh) transfers the `.deb` packages and the wheel to the board and then does the following. The sudo password is read from the terminal (or from the `CORAL_SUDO_PASSWORD` environment variable).

1. Installs `libedgetpu1-std` (`libedgetpu1-max` with `--variant max`), `libedgetpu-dev` and LiteRT's C API (`libtensorflowlite-c2`, `libtensorflowlite-c-dev`) system-wide with `dpkg -i`
2. Creates `~/.litert` (when `ensurepip` is missing, pip is installed with `get-pip.py`)
3. Installs Pillow, `opencv-python-headless`, and the PyCoral wheel with pip (`ai-edge-litert` comes in as a dependency of the wheel)
4. Checks the imports and Edge TPU detection

`edgetpu/install-board.sh --venv-only` skips step 1. The wheel bundles `libedgetpu.so.1`, so PyCoral works without root access.

On success it prints:

```text
python 3.13.5 numpy 2.5.5 Pillow 13.0.0
ai-edge-litert 2.4.1 pycoral 2.0.3
edgetpu runtime: BuildLabel(COMPILER=14.2.0,DATE=Dec 12 2026,TIME=03:49:53), RuntimeVersion(14)
edgetpu devices: [{'type': 'pci', 'path': '/dev/apex_0'}]
```

## Switching between std and max

std is the default. Switch to max to run a Coral USB Accelerator at the maximum frequency.

```bash
edgetpu/install-board.sh --variant max --accept-max-warning   # switch to max
edgetpu/install-board.sh                                      # back to std
```

The script replaces the `.deb` and the wheel together, so both are the same variant. `libedgetpu1-std` and `libedgetpu1-max` cannot be installed side by side, so it removes the other variant and `libedgetpu-dev` first and installs them again. PyCoral uses the library bundled in the wheel, so replacing only the `.deb` does not change PyCoral's speed.

!!! warning "The USB Accelerator gets hot with max"

    The `libedgetpu1-max` package asks you to accept this warning: the USB Accelerator may heat up depending on the workload and operating frequency, and touching the metal part after it has run for an extended time may cause discomfort or skin burns. At the maximum frequency, operate it at an ambient temperature of 25 °C or less (35 °C or less with std).

    With `--variant max` alone, the script prints this warning and exits without changing anything. `--accept-max-warning` states that you have read it, and passes the same answer to the package's question.

Median of 100 inferences with a USB Accelerator on the USB-A port of the Coral Dev Board. The outputs were the same in every combination.

| Model | Built-in Edge TPU (PCIe) | USB, std | USB, max |
|---|---|---|---|
| MobileNet V2 (bird classification) | 2.90 ms | 4.47 ms | 2.95 ms |
| SSD MobileNet V2 (object detection) | 11.75 ms | 17.37 ms | 13.98 ms |

`kernel/debian13/prepare-rootfs.sh`, which builds the Debian rootfs, takes the variant as its fourth argument (see [Debian 13 migration](debian13_migration.md)).

## Usage

```bash
source ~/.litert/bin/activate
cd ~/work/pycoral-examples
python classify_image.py -m mobilenet_v2_1.0_224_inat_bird_quant_edgetpu.tflite \
    -l inat_bird_labels.txt -i parrot.jpg
```

The PyCoral API is unchanged. To load the delegate directly from LiteRT without PyCoral, pass the path of the bundled library.

```python
import os
import pycoral.pybind
from ai_edge_litert.interpreter import Interpreter, load_delegate

lib = os.path.join(os.path.dirname(pycoral.pybind.__file__), "libedgetpu.so.1")
interpreter = Interpreter(model_path="model_edgetpu.tflite",
                          experimental_delegates=[load_delegate(lib)])
```

With the `.deb` packages installed system-wide, `load_delegate("libedgetpu.so.1")` by name loads a library from the same build. C/C++ code uses LiteRT's C API (`libtensorflowlite_c.so.2`) and `edgetpu_c.h` ([Image Classification on the Edge TPU (C++)](../development/edgetpu_classify.md)).

## Verification results

Results of running the [PyCoral API Examples](../development/pycoral_examples.md) in the new environment:

| Example | Result |
|---|---|
| `classify_image.py` | Scarlet Macaw 0.78516, 2nd 2.83 ms |
| `detect_image.py` | tie 0.840 / person 0.805, 2nd 10.91 ms |
| `semantic_segmentation.py` | 2nd 86.32 ms |
| `movenet_pose_estimation.py` | Keypoints printed |
| `small_object_detection.py` | Detections printed |
| `imprinting_learning.py` | Top-1 98% |
| `backprop_last_layer.py` | Test accuracy 89.37% |
| `edgetpu.run_inference()` | Same result as `interpreter.invoke()` |
| `load_delegate("libedgetpu.so.1")` (system `.deb`) | Loads `/usr/lib/aarch64-linux-gnu/libedgetpu.so.1.0`; Scarlet Macaw 0.78516 |

The same `classify_image.py` in the Python 3.7 environment, before it was replaced, gave 0.75781 and 2.84 ms for the second inference. The cause of the score difference was not isolated.

!!! note "Pipelined inference"
    Running a two-segment Inception v3 through `PipelinedModelRunner` on the single Edge TPU returns a correct first frame and all-zero outputs from the second frame on. The Python 3.7 environment behaved the same before it was replaced.

    The cause is not `PipelinedModelRunner` but sharing one Edge TPU between the segments of a segmented model. Calling `invoke()` on the two segments alternately, without `PipelinedModelRunner`, reproduces it.

    - Segments produced by `edgetpu_compiler --num_segments` carry the same parameter-caching token (`0xcb25777a4375d7ef` for both segments of the tested model). Their cached parameters are 5.8 MB and 7.6 MB.
    - libedgetpu treats models with the same token as able to keep their parameters in the Edge TPU cache together. It [drops its cache bookkeeping only when the token changes](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/driver.cc#L374-L378) and [does not upload a model's parameters again](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/driver.cc#L401-L416) once they were cached.
    - After the parameters of the second segment are uploaded, the first segment therefore runs without a new upload. Its output is corrupted (the number of non-zero elements changes from 32039 to 85865), and the second segment turns that input into all-zero output. The likely reason is that the parameters of the two segments overlap in the cache; the cache layout itself was not inspected.
    - Running a model with a different token once between the segments, which makes the driver drop its bookkeeping, gives correct results for every frame (parameters are then uploaded every time, so about 21 ms / 14 ms per segment becomes about 35 ms / 32 ms).

    Segmented models are meant to run with one Edge TPU per segment, and the PyCoral example `model_pipelining_classify_image.py` raises an error when there are fewer Edge TPUs than segments. A Coral Dev Board on its own, with one Edge TPU, cannot run a segmented model as a pipeline. A model that is not segmented, passed to `PipelinedModelRunner` as a single segment, returns correct results for every frame.

    It works with a second Edge TPU: a Coral USB Accelerator on the USB-A port. With the first segment on `pci:0` and the second on `usb:0`, `PipelinedModelRunner` returned correct results for all 20 frames (28.8 ms per frame). On its own, the USB Accelerator ran the bird classification model in 4.5 to 4.7 ms from the second inference on (2.8 ms on the built-in Edge TPU; the libedgetpu bundled in the wheel is the `std` variant; see "Switching between std and max" for `max`). Using the USB-A port on the mainline kernel needs a DTB with `snps,dis_u3_susphy_quirk` in `&usb_dwc3_1`.

    Separately, with the feranick version of libcoral as is, passing an interpreter without the Edge TPU delegate (a CPU model) to `PipelinedModelRunner` ends in a segmentation fault inside the constructor. XNNPACK being on or off makes no difference.

    The constructor of `SegmentRunner` in libcoral takes the Edge TPU context from the interpreter and [dereferences it without checking for null](https://github.com/feranick/libcoral/blob/4e721ac1e0c983b8b8eaffb68093869452c6ecc6/coral/pipeline/internal/segment_runner.h#L80-L86). That context is null for an interpreter without the Edge TPU delegate. The google-coral version of libcoral has the same code. [libcoral.patch](https://github.com/owhinata/coral-dev/blob/bb040638fcae17a26025d274faa2c7fd4761fc67/edgetpu/patches/libcoral.patch) adds a null check at that one place, and with the wheel built here a CPU model returns correct results for every frame. Results for an Edge TPU model are unchanged.

## How it works

### Include path mapping

The LiteRT sources include `tflite/...`, while libedgetpu, libcoral, and pycoral still include the TensorFlow-era `tensorflow/lite/...`. A [symlink](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt#L103-L105) `tensorflow/lite -> LiteRT/tflite` in the build directory lets them build without changes to the C++ sources.

### Why PyCoral and LiteRT versions must match

The PyCoral native extension [`_pywrap_coral`](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt#L236-L273) receives the `tflite::Interpreter` pointer created by `ai-edge-litert` (`interpreter._native_handle()`) and operates on it with its own statically linked copy of LiteRT. The `ai-edge-litert` wheel does not export the TFLite C++ symbols, so dynamic linking is not possible. The class layouts must agree, so the extension is built from the same LiteRT version as the wheel. When updating `ai-edge-litert`, update LiteRT in `versions.env` and rebuild.

A Python extension links with unresolved symbols allowed, so the build [checks for unresolved symbols](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt#L275-L280) afterwards.

### Bundled libedgetpu

The wheel bundles `pycoral/pybind/libedgetpu.so.1`, which `_pywrap_coral` loads through `RUNPATH=$ORIGIN`. PyCoral is patched to [prefer the bundled library](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/patches/pycoral.patch#L25-L32). The venv therefore does not depend on which libedgetpu version is installed system-wide, and with `--venv-only` it works without root access.

### Changes to the feranick forks

There are only three patches.

| Patch | Change |
|---|---|
| [pycoral.patch](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/patches/pycoral.patch) | Import `ai_edge_litert` before `tflite_runtime`, prefer the bundled libedgetpu, depend on `ai-edge-litert` |
| [libedgetpu.patch](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/patches/libedgetpu.patch) | Debian package version and dependency (`libgcc1` → `libgcc-s1`) |
| [libcoral.patch](https://github.com/owhinata/coral-dev/blob/bb040638fcae17a26025d274faa2c7fd4761fc67/edgetpu/patches/libcoral.patch) | Null check so that `PipelinedModelRunner` does not crash on an interpreter without the Edge TPU delegate |

The feranick forks pull in the TensorFlow repository through Bazel. This setup instead uses a [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/CMakeLists.txt) on top of LiteRT's CMake build. The libedgetpu source list matches `makefile_build/Makefile` in the feranick fork.

## Limitations

- `edgetpu_compiler`, which produces Edge TPU models, stopped at 16.0 in 2021. A newer runtime does not add operations that can run on the Edge TPU.
- CPU execution uses the XNNPACK delegate from `ai-edge-litert`. It is disabled in the LiteRT copy statically linked into PyCoral.
