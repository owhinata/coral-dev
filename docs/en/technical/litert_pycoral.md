# PyCoral on LiteRT and Python 3.13

This records how the Coral Dev Board running Debian 13 was set up to use the Edge TPU from the system Python 3.13 and LiteRT (`ai-edge-litert`). libedgetpu and PyCoral are cross-built against the LiteRT sources and installed into a venv on the board.

The `~/.venvs/pycoral` venv from the [Debian 13 migration](debian13_migration.md) (Python 3.7 copied from Mendel) is left in place and coexists with the new environment.

## Components

| Component | Version | Source |
|---|---|---|
| Python | 3.13.5 | Debian 13 system Python |
| LiteRT runtime | `ai-edge-litert` 2.4.1 | PyPI |
| LiteRT sources | v2.4.2 | [google-ai-edge/LiteRT](https://github.com/google-ai-edge/LiteRT) |
| libedgetpu | 16.0 (built for LiteRT v2.4.2) | [feranick/libedgetpu](https://github.com/feranick/libedgetpu) |
| PyCoral | 2.0.3 (built for cp313) | [feranick/pycoral](https://github.com/feranick/pycoral), [feranick/libcoral](https://github.com/feranick/libcoral) |
| Kernel drivers | gasket / apex | From the [mainline kernel port](linux_mainline_port.md) |

TensorFlow Lite was renamed LiteRT, and the Python runtime moved from `tflite-runtime` to `ai-edge-litert`. Google's official libedgetpu and PyCoral stopped at TensorFlow Lite 2.5 / Python 3.9 in 2021, so this setup starts from the community-maintained feranick forks. The pinned commits are in [versions.env](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/versions.env).

The latest `ai-edge-litert` on PyPI is 2.4.1. LiteRT v2.4.1 and v2.4.2 differ only in Android and option handling; the runtime under `tflite/` is identical, so the wheel is combined with binaries built from the v2.4.2 sources.

## Prerequisites

- Docker and git on the PC. Fetching sources and building need network access.
- The board boots Debian 13 with mainline 7.3.0-imx-coral+, and a normal user can use `/dev/apex_0`.
- The board can reach the internet (pip is used). Root is not required.

## Build

Run from the repository root. Artifacts are written to `edgetpu/out/dist/`.

```bash
edgetpu/build.sh all
```

`all` runs these four stages in order. Each can also be run on its own.

| Command | Action |
|---|---|
| `edgetpu/build.sh image` | Build the `coral-edgetpu-builder` Docker image (Debian trixie with the arm64 cross compiler) |
| `edgetpu/build.sh fetch` | Fetch the pinned sources into `edgetpu/src/` and apply the patches |
| `edgetpu/build.sh build` | Build the host flatc, `libedgetpu.so.1` (std / max), and `_pywrap_coral` |
| `edgetpu/build.sh package` | Create the `.deb` packages and the PyCoral wheel |

The output files are:

| File | Contents |
|---|---|
| `pycoral-2.0.3+litert2.4.2-cp313-cp313-linux_aarch64.whl` | PyCoral, bundling `libedgetpu.so.1` (std) |
| `libedgetpu1-std_16.0litert2.4.2-1_arm64.deb` | libedgetpu (reduced operating frequency over USB) |
| `libedgetpu1-max_16.0litert2.4.2-1_arm64.deb` | libedgetpu (maximum operating frequency over USB) |
| `libedgetpu-dev_16.0litert2.4.2-1_arm64.deb` | `edgetpu.h` / `edgetpu_c.h` |

std and max differ only in the operating frequency of the USB Accelerator. The Edge TPU on the Dev Board is attached over PCIe, so both behave the same there.

## Install on the board

```bash
edgetpu/install-board.sh
```

[install-board.sh](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/install-board.sh) transfers the wheel to the board and then:

1. Creates `~/.venvs/litert` with `python3 -m venv --without-pip` (Debian's `python3` has no `ensurepip`, so pip is installed with `get-pip.py`)
2. Installs `ai-edge-litert`, Pillow, and `opencv-python-headless` with pip
3. Installs the PyCoral wheel
4. Checks the imports and Edge TPU detection

On success it prints:

```text
python 3.13.5 numpy 2.5.5 Pillow 13.0.0
ai-edge-litert 2.4.1 pycoral 2.0.3
edgetpu runtime: BuildLabel(COMPILER=14.2.0,DATE=Dec 12 2026,TIME=03:49:53), RuntimeVersion(14)
edgetpu devices: [{'type': 'pci', 'path': '/dev/apex_0'}]
```

## Usage

```bash
source ~/.venvs/litert/bin/activate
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

!!! warning "Do not load the system libedgetpu"
    `load_delegate("libedgetpu.so.1")` with only the name may load `/usr/lib/aarch64-linux-gnu/libedgetpu.so.1` copied from Mendel, which was built for TensorFlow Lite 2.5 and does not match LiteRT 2.4. Pass the bundled library path, or use `pycoral.utils.edgetpu.make_interpreter()`.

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

The same `classify_image.py` in the Python 3.7 environment gave 0.75781 and 2.84 ms for the second inference. The cause of the score difference was not isolated.

!!! note "Pipelined inference"
    Running a two-segment Inception v3 through `PipelinedModelRunner` on the single Edge TPU returned a correct first frame and all-zero outputs from the second frame on. The Python 3.7 environment behaves the same; the cause was not investigated.

## How it works

### Include path mapping

The LiteRT sources include `tflite/...`, while libedgetpu, libcoral, and pycoral still include the TensorFlow-era `tensorflow/lite/...`. A [symlink](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/CMakeLists.txt#L37-L39) `tensorflow/lite -> LiteRT/tflite` in the build directory lets them build without changes to the C++ sources.

### Why PyCoral and LiteRT versions must match

The PyCoral native extension [`_pywrap_coral`](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/CMakeLists.txt#L169-L203) receives the `tflite::Interpreter` pointer created by `ai-edge-litert` (`interpreter._native_handle()`) and operates on it with its own statically linked copy of LiteRT. The `ai-edge-litert` wheel does not export the TFLite C++ symbols, so dynamic linking is not possible. The class layouts must agree, so the extension is built from the same LiteRT version as the wheel. When updating `ai-edge-litert`, update LiteRT in `versions.env` and rebuild.

A Python extension links with unresolved symbols allowed, so the build [checks for unresolved symbols](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/build.sh#L66-L73) afterwards.

### Bundled libedgetpu

The wheel bundles `pycoral/pybind/libedgetpu.so.1`, which `_pywrap_coral` loads through `RUNPATH=$ORIGIN`. PyCoral is patched to [prefer the bundled library](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/patches/pycoral.patch#L25-L32). No root access is needed, and the Python 3.7 environment that uses the Mendel-era system libedgetpu keeps working.

### Changes to the feranick forks

There are only two patches.

| Patch | Change |
|---|---|
| [pycoral.patch](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/patches/pycoral.patch) | Import `ai_edge_litert` before `tflite_runtime`, prefer the bundled libedgetpu, depend on `ai-edge-litert` |
| [libedgetpu.patch](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/patches/libedgetpu.patch) | Debian package version and dependency (`libgcc1` → `libgcc-s1`) |

The feranick forks pull in the TensorFlow repository through Bazel. This setup instead uses a [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/CMakeLists.txt) on top of LiteRT's CMake build. The libedgetpu source list matches `makefile_build/Makefile` in the feranick fork.

## Installing the .deb packages system-wide

To use `edgetpu.h` from C++, transfer the `.deb` files to the board and install them as root.

```bash
sudo dpkg -i libedgetpu1-std_16.0litert2.4.2-1_arm64.deb libedgetpu-dev_16.0litert2.4.2-1_arm64.deb
```

!!! warning "Effect on the Python 3.7 environment"
    The `.deb` replaces `/usr/lib/aarch64-linux-gnu/libedgetpu.so.1`. `~/.venvs/pycoral` (Python 3.7, TensorFlow Lite 2.5) uses that library and will stop working. To keep it, first copy the original library into `~/.venvs/pycoral/lib/`; that environment adds the directory to `LD_LIBRARY_PATH` on activation. Installing these `.deb` packages was not verified on this board.

## Limitations

- The ctest targets of `apps/pycoral-examples` and `apps/pycoral-benchmark` call `python3` directly on the board. They need to be changed to use `~/.venvs/litert/bin/python` to run in the new environment.
- `edgetpu_compiler`, which produces Edge TPU models, stopped at 16.0 in 2021. A newer runtime does not add operations that can run on the Edge TPU.
- CPU execution uses the XNNPACK delegate from `ai-edge-litert`. It is disabled in the LiteRT copy statically linked into PyCoral.
