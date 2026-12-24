# pycoral Benchmark

This is a self-contained app that runs the [pycoral](https://github.com/google-coral/pycoral) inference benchmarks. It does not need a clone of the pycoral repository or a `PYTHONPATH` setting. The benchmarks run in three environments: the Edge TPU, the board CPU, and the development PC CPU.

## Prerequisites

- Docker usable on the PC. CMake and Ninja are in the container (see [App Build Environment](../setup/getting_started.md#cross-compiler))
- Internet access (used the first time, to download the models and to create the Docker image)
- To run on the board: `ai-edge-litert` and PyCoral installed in the venv `~/.litert` on the board (see [LiteRT + PyCoral](../technical/litert_pycoral.md))
- To run the script directly on the development PC: a Python 3 venv with `ai-edge-litert` and `numpy` installed. The test `inference-cpu-local` uses the venv in the container (`/opt/litert`), so it does not need a venv on the PC

## Design

### Why self-contained

Running the benchmarks from the pycoral repository requires cloning the repository and setting `PYTHONPATH`. That approach also conflicts with the system pycoral package. This app keeps the benchmark scripts and the model download in `apps/pycoral-benchmark/`, which avoids both problems.

### Conditional imports

The inference benchmark script imports `pycoral` only in Edge TPU mode (`--device edgetpu`). In CPU mode (`--device cpu`), it uses only `ai_edge_litert`. Where `ai_edge_litert` is not available, it falls back to `tflite_runtime`. The CPU benchmark therefore runs on a development PC that does not have pycoral installed.

### Benchmark management with ctest

The app registers the benchmarks as ctest tests and classifies them with labels. Benchmarks that run on the board are registered with `coral_add_board_test()` (`cmake/coral-board.cmake`), and benchmarks that run on the development PC with `add_test()`. With the `ctest` filters, you can run only the Edge TPU benchmarks or only the CPU benchmarks. A test that runs on the board passes when the exit status of its command is 0. Before it, the test `deploy` transfers the files.

## CMakeLists.txt

**`apps/pycoral-benchmark/CMakeLists.txt`** (excerpt: the parts for the inference benchmark):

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

# What the target deploy copies to the board
install(FILES src/inference_benchmark.py DESTINATION .)
foreach(model ${MODELS})
    install(FILES "${MODEL_DIR}/${model}.tflite" "${MODEL_DIR}/${model}_edgetpu.tflite"
            DESTINATION .)
endforeach()

# --- Deploy ---
include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/coral-board.cmake)
coral_add_board_targets()

# --- Tests (ctest) ---
coral_add_board_test(inference-edgetpu
    "${BOARD_PYTHON} inference_benchmark.py --device edgetpu" ""
    LABELS edgetpu inference)
coral_add_board_test(inference-cpu
    "${BOARD_PYTHON} inference_benchmark.py --device cpu" ""
    LABELS cpu inference)
```

`project(pycoral-benchmark NONE)` skips compiler detection (this app consists of Python scripts only). The third argument of `coral_add_board_test()` is the pattern to match against the output. With an empty string, only the exit status is checked. `BOARD_PYTHON` is the Python of the venv on the board (`/home/mendel/.litert/bin/python`); `coral-board.cmake` defines it as a cache variable. `file(DOWNLOAD ...)` automatically downloads 12 model files (the CPU and Edge TPU versions of 6 models) from google-coral/test_data. The actual `CMakeLists.txt` also downloads the model for imprinting (Edge TPU version only) and defines the other tests in the [ctest list](#ctest-list).

## Model Download

Run the following commands from the repository root directory (for the `coral` command, see [App Build Environment](../setup/getting_started.md#cross-compiler)).

```bash
source apps/coral.sh    # once per shell
coral cmake -G Ninja -S apps/pycoral-benchmark -B build/pycoral-benchmark
```

CMake saves the downloaded models to `build/pycoral-benchmark/models/`.

### Target Models

| Base Name | CPU Version | Edge TPU Version |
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
coral cmake --build build/pycoral-benchmark --target deploy
```

The `deploy` target transfers the scripts and the model files to `/home/mendel/work/pycoral-benchmark/` on the board.

### Run Benchmarks (ctest)

```bash
# Run all benchmarks
coral ctest --test-dir build/pycoral-benchmark -V

# Edge TPU only
coral ctest --test-dir build/pycoral-benchmark -V -L edgetpu

# CPU only
coral ctest --test-dir build/pycoral-benchmark -V -L cpu

# inference only (filter by name)
coral ctest --test-dir build/pycoral-benchmark -V -R inference
```

## Running on Development PC

The test `inference-cpu-local` runs the inference benchmark on the CPU of the development PC. It uses the Python of the venv in the container (`/opt/litert`). This venv has the same version of `ai-edge-litert` (2.4.1) as the venv on the board. This test does not use the board.

```bash
coral ctest --test-dir build/pycoral-benchmark -V -L local
```

You can also run the script directly. The following example uses the venv of the repository (`.venv`).

```bash
source .venv/bin/activate
pip install -r requirements.txt
python3 apps/pycoral-benchmark/src/inference_benchmark.py \
    --device cpu --model-dir build/pycoral-benchmark/models
```

---

## CMake Targets / ctest List { #cmake-targets }

### Configuration

```bash
coral cmake -G Ninja -S apps/pycoral-benchmark -B build/pycoral-benchmark
```

### Target List

| Target | Command | Description |
|--------|---------|-------------|
| `deploy` | `coral cmake --build build/pycoral-benchmark --target deploy` | Transfer the scripts and models to the board |

### ctest List { #ctest-list }

| Test Name | Labels | Description |
|-----------|--------|-------------|
| `deploy` | `board` | Transfers the scripts and models to the board (runs automatically before the tests that use the board) |
| `inference-edgetpu` | `edgetpu`, `inference` | Inference benchmark on the Edge TPU |
| `inference-cpu` | `cpu`, `inference` | Inference benchmark on the board CPU |
| `inference-cpu-local` | `cpu`, `inference`, `local` | Inference benchmark on the development PC CPU |
| `softmax-regression` | `cpu`, `softmax-regression` | Softmax regression training benchmark |
| `imprinting` | `edgetpu`, `imprinting` | Weight imprinting training benchmark |
| `online-imprinting` | `edgetpu`, `imprinting` | Online imprinting inference benchmark |

All tests except `inference-cpu-local` also have the label `board`. With `-LE board`, only the tests that do not use the board run.

### Connection Settings

Change the connection target with CMake cache variables.

| Variable | Default | Description |
|----------|---------|-------------|
| `CORAL_IP` | empty (the environment variable, or auto-detected with mdt) | IP address of the Coral Dev Board |

## Benchmark Results

Measurement conditions for the board values: Debian 13, kernel 7.3, LiteRT 2.4.2 (`ai-edge-litert` 2.4.1), and the max variant of libedgetpu. CPU inference on the board runs on one thread because the script does not set a thread count. For multi-threaded values, see the [LiteRT benchmark](litert_benchmark.md).

=== "Inference"

    The values in the tables are statistics of the time of one `interpreter.invoke()` call, measured the number of times given in each heading. The input is random data, and the times do not include setting the input or reading the output. They also do not include loading the model or the one `invoke()` call that runs before the measurement (warm-up).

    ### Edge TPU Inference Time (Board, 200 iterations) { #edge-tpu-board-200-iterations }

    | Model | Mean (ms) | Std (ms) | Min (ms) | Max (ms) |
    |-------|-----------|----------|----------|----------|
    | inception_v1_224_quant_edgetpu | 4.41 | 0.01 | 4.41 | 4.51 |
    | inception_v4_299_quant_edgetpu | 100.00 | 0.04 | 99.94 | 100.39 |
    | mobilenet_v1_1.0_224_quant_edgetpu | 2.66 | 0.00 | 2.65 | 2.70 |
    | mobilenet_v2_1.0_224_quant_edgetpu | 2.90 | 0.01 | 2.90 | 2.94 |
    | ssd_mobilenet_v1_coco_quant_postprocess_edgetpu | 7.71 | 0.03 | 7.66 | 7.82 |
    | ssd_mobilenet_v2_face_quant_postprocess_edgetpu | 6.17 | 0.01 | 6.16 | 6.20 |

    ### CPU Inference Time (Board, 20 iterations) { #cpu-board-20-iterations }

    | Model | Mean (ms) | Std (ms) | Min (ms) | Max (ms) |
    |-------|-----------|----------|----------|----------|
    | inception_v1_224_quant | 340.23 | 0.08 | 340.09 | 340.42 |
    | inception_v4_299_quant | 2684.94 | 1.20 | 2683.60 | 2687.91 |
    | mobilenet_v1_1.0_224_quant | 135.69 | 0.04 | 135.62 | 135.79 |
    | mobilenet_v2_1.0_224_quant | 85.25 | 0.05 | 85.16 | 85.35 |
    | ssd_mobilenet_v1_coco_quant_postprocess | 293.57 | 0.25 | 293.36 | 294.60 |
    | ssd_mobilenet_v2_face_quant_postprocess | 216.54 | 0.14 | 216.38 | 217.03 |

    ### CPU Inference Time (Development PC, 20 iterations) { #cpu-dev-pc-20-iterations }

    The development PC used for the measurement has an AMD Ryzen 7 8840U (16 threads) and 16 GB of memory.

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

    | Classes | Feature dimensions | Training time (ms) | Validation accuracy |
    |---------|----------|-----------|----------|
    | 4 | 256 | 1002.58 | 24.22 % |
    | 16 | 256 | 1424.94 | 7.81 % |
    | 4 | 1024 | 4929.34 | 26.17 % |
    | 16 | 1024 | 6082.57 | 5.08 % |

    The accuracy is low because the training data and the validation data are random. This is the expected result.

=== "Imprinting"

    ### Weight Imprinting Training (Board Edge TPU, 10 categories x 20 images)

    The training time is the sum, over all images, of setting the input, inference with the feature extraction model (Edge TPU) and the weight update (`ImprintingEngine.train()`), plus the serialization of the trained model (`serialize_model()`).

    | Model | Training time (ms) |
    |-------|--------------------|
    | mobilenet_v1_1.0_224_l2norm_quant_edgetpu | 722.59 |

    ### Online Imprinting Inference (Board Edge TPU, 10 categories x 20 images)

    After training each category, the benchmark creates an interpreter from the updated model and runs one inference. The value in the table is the total over the 10 categories of the time for this step (model serialization, interpreter creation, setting the input, inference, and reading the classification result).

    | Model | Interpreter creation and inference, total (ms) |
    |-------|--------------------|
    | mobilenet_v1_1.0_224_l2norm_quant_edgetpu | 241.52 |
