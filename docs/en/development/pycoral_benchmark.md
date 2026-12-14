# pycoral Benchmark

A self-contained app for running [pycoral](https://github.com/google-coral/pycoral) inference benchmarks. No repository cloning or `PYTHONPATH` configuration is needed. Supports execution on Edge TPU, board CPU, and development PC CPU.

## Prerequisites

- CMake 3.16 or later
- Internet connection (only for the initial model download)
- Board execution: `ai-edge-litert` and PyCoral installed in the venv `~/.litert` on the board (see [LiteRT + PyCoral](../technical/litert_pycoral.md))
- Dev PC execution: Python 3 + venv with `ai-edge-litert` (successor to `tflite-runtime`) and `numpy` installed

## Design

### Why self-contained

Running benchmarks from the pycoral repository requires cloning the repo and configuring `PYTHONPATH`. There are also conflicts with the system pycoral package. This app consolidates benchmark scripts and model files in `apps/pycoral-benchmark/`, eliminating these issues.

### Conditional imports

`pycoral` is only imported in Edge TPU mode. CPU mode uses only `ai_edge_litert` (falling back to `tflite_runtime` when it is missing), so CPU benchmarks can run on development PCs without pycoral installed.

### Benchmark management with ctest

Benchmarks are registered with `enable_testing()` + `add_test()` and classified by labels. The `ctest` filter feature allows selective execution of Edge TPU / CPU benchmarks. To add future benchmarks, simply add `add_test()` + `set_tests_properties()`.

## CMakeLists.txt

**`apps/pycoral-benchmark/CMakeLists.txt`**:

```cmake
cmake_minimum_required(VERSION 3.16)
project(pycoral-benchmark NONE)

# --- Download test models from google-coral/test_data ---
set(MODEL_DIR "${CMAKE_CURRENT_BINARY_DIR}/models")
set(MODEL_BASE_URL "https://github.com/google-coral/test_data/raw/master")

set(MODELS
    inception_v1_224_quant
    inception_v4_299_quant
    mobilenet_v1_1.0_224_quant
    mobilenet_v2_1.0_224_quant
    ssd_mobilenet_v1_coco_quant_postprocess
    ssd_mobilenet_v2_face_quant_postprocess
)

file(MAKE_DIRECTORY ${MODEL_DIR})

foreach(model ${MODELS})
    # CPU version
    if(NOT EXISTS "${MODEL_DIR}/${model}.tflite")
        message(STATUS "Downloading ${model}.tflite ...")
        file(DOWNLOAD
            "${MODEL_BASE_URL}/${model}.tflite"
            "${MODEL_DIR}/${model}.tflite"
            SHOW_PROGRESS
        )
    endif()

    # Edge TPU version
    if(NOT EXISTS "${MODEL_DIR}/${model}_edgetpu.tflite")
        message(STATUS "Downloading ${model}_edgetpu.tflite ...")
        file(DOWNLOAD
            "${MODEL_BASE_URL}/${model}_edgetpu.tflite"
            "${MODEL_DIR}/${model}_edgetpu.tflite"
            SHOW_PROGRESS
        )
    endif()
endforeach()

# --- Deploy ---
include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-deploy.cmake)

set(DEPLOY_DIR /home/mendel/work/pycoral-benchmark)

# Collect deploy file mappings (flat: all files go to DEPLOY_DIR root)
set(DEPLOY_FILES
    "${CMAKE_CURRENT_SOURCE_DIR}/src/inference_benchmark.py:inference_benchmark.py"
)
foreach(model ${MODELS})
    list(APPEND DEPLOY_FILES
        "${MODEL_DIR}/${model}.tflite:${model}.tflite"
        "${MODEL_DIR}/${model}_edgetpu.tflite:${model}_edgetpu.tflite"
    )
endforeach()

coral_add_deploy_target(
    DEPLOY_DIR ${DEPLOY_DIR}
    FILES ${DEPLOY_FILES}
)

# --- Tests (ctest) ---
enable_testing()

# PyCoral lives in the venv, not in the system python3.
set(BOARD_PYTHON /home/mendel/.litert/bin/python CACHE STRING
    "Python interpreter on the board (venv with PyCoral)")

add_test(NAME inference-edgetpu
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
            "cd ${DEPLOY_DIR} && ${BOARD_PYTHON} inference_benchmark.py --device edgetpu"
)
set_tests_properties(inference-edgetpu PROPERTIES LABELS "edgetpu;inference")

add_test(NAME inference-cpu
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
            "cd ${DEPLOY_DIR} && ${BOARD_PYTHON} inference_benchmark.py --device cpu"
)
set_tests_properties(inference-cpu PROPERTIES LABELS "cpu;inference")
```

`project(pycoral-benchmark NONE)` skips compiler detection, so no toolchain file is needed for configure. `file(DOWNLOAD ...)` automatically downloads 12 models (6 models x CPU/TPU) from google-coral/test_data.

## Model Download

Run from the repository root directory. No toolchain file is needed.

```bash
cmake -B build/pycoral-benchmark -S apps/pycoral-benchmark
```

Downloaded models are saved to `build/pycoral-benchmark/models/`.

### Target Models

| Base Name | CPU Version | TPU Version |
|-----------|-------------|-------------|
| inception_v1_224_quant | `.tflite` | `_edgetpu.tflite` |
| inception_v4_299_quant | `.tflite` | `_edgetpu.tflite` |
| mobilenet_v1_1.0_224_quant | `.tflite` | `_edgetpu.tflite` |
| mobilenet_v2_1.0_224_quant | `.tflite` | `_edgetpu.tflite` |
| ssd_mobilenet_v1_coco_quant_postprocess | `.tflite` | `_edgetpu.tflite` |
| ssd_mobilenet_v2_face_quant_postprocess | `.tflite` | `_edgetpu.tflite` |

## Deploy and Run

### Deploy to Board

```bash
cmake --build build/pycoral-benchmark --target deploy
```

Scripts and model files are transferred to `/home/mendel/work/pycoral-benchmark/` on the board.

### Run Benchmarks (ctest)

```bash
# Run all benchmarks
ctest --test-dir build/pycoral-benchmark -V

# Edge TPU only
ctest --test-dir build/pycoral-benchmark -V -L edgetpu

# CPU only
ctest --test-dir build/pycoral-benchmark -V -L cpu

# inference only (filter by name)
ctest --test-dir build/pycoral-benchmark -V -R inference
```

## Running on Development PC

CPU benchmarks can be run via ctest in a venv environment.

```bash
source .venv/bin/activate
pip install -r requirements.txt
ctest --test-dir build/pycoral-benchmark -V -L local
```

Direct execution is also possible:

```bash
python3 apps/pycoral-benchmark/src/inference_benchmark.py \
    --device cpu --model-dir build/pycoral-benchmark/models
```

---

## CMake Targets / ctest List { #cmake-targets }

### Configuration

```bash
cmake -B build/pycoral-benchmark -S apps/pycoral-benchmark
```

### Target List

| Target | Command | Description |
|--------|---------|-------------|
| `deploy` | `cmake --build build/pycoral-benchmark --target deploy` | Transfer scripts + models to board |

### ctest List

| Test Name | Labels | Description |
|-----------|--------|-------------|
| `inference-edgetpu` | `edgetpu`, `inference` | Edge TPU inference benchmark |
| `inference-cpu` | `cpu`, `inference` | Board CPU inference benchmark |
| `inference-cpu-local` | `cpu`, `inference`, `local` | Dev PC CPU inference benchmark |
| `softmax-regression` | `cpu`, `softmax-regression` | Softmax regression training benchmark |
| `imprinting` | `edgetpu`, `imprinting` | Weight imprinting training benchmark |
| `online-imprinting` | `edgetpu`, `imprinting` | Online imprinting inference benchmark |

### Connection Settings

Customize connection parameters via CMake cache variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `CORAL_IP` | (empty = auto-detect via mdt) | Coral Dev Board IP address |

## Benchmark Results

The board numbers were measured with Debian 13, kernel 7.3, LiteRT 2.4.2 (`ai-edge-litert` 2.4.1), and the max variant of libedgetpu. CPU inference on the board runs on one thread because no thread count is set; see the [LiteRT benchmark](litert_benchmark.md) for multi-threaded numbers.

=== "Inference"

    ### Edge TPU (Board, 200 iterations)

    | Model | Mean (ms) | Std (ms) | Min (ms) | Max (ms) |
    |-------|-----------|----------|----------|----------|
    | inception_v1_224_quant_edgetpu | 4.41 | 0.01 | 4.41 | 4.51 |
    | inception_v4_299_quant_edgetpu | 100.00 | 0.04 | 99.94 | 100.39 |
    | mobilenet_v1_1.0_224_quant_edgetpu | 2.66 | 0.00 | 2.65 | 2.70 |
    | mobilenet_v2_1.0_224_quant_edgetpu | 2.90 | 0.01 | 2.90 | 2.94 |
    | ssd_mobilenet_v1_coco_quant_postprocess_edgetpu | 7.71 | 0.03 | 7.66 | 7.82 |
    | ssd_mobilenet_v2_face_quant_postprocess_edgetpu | 6.17 | 0.01 | 6.16 | 6.20 |

    ### CPU (Board, 20 iterations)

    | Model | Mean (ms) | Std (ms) | Min (ms) | Max (ms) |
    |-------|-----------|----------|----------|----------|
    | inception_v1_224_quant | 340.23 | 0.08 | 340.09 | 340.42 |
    | inception_v4_299_quant | 2684.94 | 1.20 | 2683.60 | 2687.91 |
    | mobilenet_v1_1.0_224_quant | 135.69 | 0.04 | 135.62 | 135.79 |
    | mobilenet_v2_1.0_224_quant | 85.25 | 0.05 | 85.16 | 85.35 |
    | ssd_mobilenet_v1_coco_quant_postprocess | 293.57 | 0.25 | 293.36 | 294.60 |
    | ssd_mobilenet_v2_face_quant_postprocess | 216.54 | 0.14 | 216.38 | 217.03 |

    ### CPU (Dev PC, 20 iterations)

    Reference specs: AMD Ryzen 7 8840U (16 threads) / 16 GB RAM

    | Model | Mean (ms) | Std (ms) | Min (ms) | Max (ms) |
    |-------|-----------|----------|----------|----------|
    | inception_v1_224_quant | 21.81 | 0.41 | 21.52 | 23.36 |
    | inception_v4_299_quant | 159.80 | 0.54 | 159.01 | 160.62 |
    | mobilenet_v1_1.0_224_quant | 8.26 | 0.14 | 8.14 | 8.57 |
    | mobilenet_v2_1.0_224_quant | 5.49 | 0.06 | 5.45 | 5.70 |
    | ssd_mobilenet_v1_coco_quant_postprocess | 17.84 | 0.12 | 17.73 | 18.24 |
    | ssd_mobilenet_v2_face_quant_postprocess | 13.94 | 0.02 | 13.88 | 14.00 |

=== "Softmax Regression"

    ### Softmax Regression Training (Board CPU, 500 SGD iterations)

    | Classes | Features | Time (ms) | Accuracy |
    |---------|----------|-----------|----------|
    | 4 | 256 | 1002.58 | 24.22% |
    | 16 | 256 | 1424.94 | 7.81% |
    | 4 | 1024 | 4929.34 | 26.17% |
    | 16 | 1024 | 6082.57 | 5.08% |

    Accuracy is low because training uses random synthetic data (this is expected behavior).

=== "Imprinting"

    ### Weight Imprinting Training (Board Edge TPU, 10 categories x 20 images)

    | Model | Training time (ms) |
    |-------|--------------------|
    | mobilenet_v1_1.0_224_l2norm_quant_edgetpu | 722.59 |

    ### Online Imprinting Inference (Board Edge TPU, 10 categories x 20 images)

    After training each category, the model is rebuilt and one inference is performed. Total inference time is reported.

    | Model | Inference time (ms) |
    |-------|--------------------|
    | mobilenet_v1_1.0_224_l2norm_quant_edgetpu | 241.52 |
