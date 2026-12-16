# LiteRT Benchmark

This makes [`benchmark_model`](https://github.com/google-ai-edge/LiteRT/tree/v2.4.2/tflite/tools/benchmark), the benchmark tool that comes with LiteRT, available on the board. It measures the inference time of a model on the Edge TPU and on the CPU (XNNPACK) without going through Python.

Unlike the [pycoral benchmark](pycoral_benchmark.md), the measurement is pure C++, and all `benchmark_model` options such as the thread count and per-operator profiling can be used as they are.

## Layout

| File | Content |
|---|---|
| [edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt#L314-L322) | The `benchmark` target cross-builds `benchmark_model` |
| [apps/litert-benchmark/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/d777934c3157696f1813e0b2e3dcb0d493344109/apps/litert-benchmark/CMakeLists.txt) | Building `benchmark_model`, model download, deploy, ctest |
| [apps/litert-benchmark/src/litert-benchmark.sh](https://github.com/owhinata/coral-dev/blob/fcfd2bf99ba25c524cbbf6d5caa677b9708923f9/apps/litert-benchmark/src/litert-benchmark.sh) | Script that measures several models and prints a table |

`benchmark_model` comes from the same LiteRT build (with XNNPACK) as libedgetpu and PyCoral. Building `apps/litert-benchmark` builds the `benchmark` target of `build/edgetpu` (ten minutes or more the first time; `build/edgetpu` is configured when `apps/litert-benchmark` is, if it is not yet). The Edge TPU is used as an external delegate by passing `libedgetpu.so.1` to `--external_delegate_path`.

## Prerequisites

- `libedgetpu1-std` or `libedgetpu1-max` is installed on the board (see [LiteRT + PyCoral](../technical/litert_pycoral.md))
- CMake 3.16 or later, and an internet connection (for the first model download only)

## Build and deploy

```bash
cmake -B build/litert-benchmark -S apps/litert-benchmark # download the models
cmake --build build/litert-benchmark                     # build benchmark_model
cmake --build build/litert-benchmark --target deploy     # copy to ~/work/litert-benchmark/ on the board
```

The models are the same six as in the pycoral benchmark (CPU and Edge TPU versions).

## Run

```bash
cmake --build build/litert-benchmark --target run        # all models on the Edge TPU
cd build/litert-benchmark && ctest -V                    # both Edge TPU and CPU
ctest -V -L edgetpu                                      # Edge TPU only
```

It can also be run directly on the board.

```bash
cd ~/work/litert-benchmark
./litert-benchmark.sh                          # all models on the Edge TPU
./litert-benchmark.sh --device cpu --threads 4 # all models on the CPU
./litert-benchmark.sh --device cpu --threads 1 mobilenet_v2_1.0_224_quant.tflite
```

| Option | Default | Content |
|---|---|---|
| `--device edgetpu\|cpu` | `edgetpu` | `edgetpu` runs `*_edgetpu.tflite` on the Edge TPU, `cpu` runs the plain models on the CPU |
| `--threads N` | 4 | Number of CPU threads |
| `--runs N` | 50 | Minimum number of measured runs |

### Using benchmark_model directly

Options the script does not have are passed to `benchmark_model` directly. `./benchmark_model --help` lists them.

```bash
# Edge TPU
./benchmark_model --graph=mobilenet_v2_1.0_224_quant_edgetpu.tflite \
    --external_delegate_path=/usr/lib/aarch64-linux-gnu/libedgetpu.so.1

# CPU, with per-operator profiling
./benchmark_model --graph=mobilenet_v2_1.0_224_quant.tflite \
    --num_threads=4 --enable_op_profiling=true
```

The CMake build of `benchmark_model` does not support the outputs that use protobuf, such as `--result_file_path`, which writes the results to a file.

## Results

Average inference time on the Coral Dev Board (i.MX 8M Quad, Debian 13, kernel 7.3, LiteRT 2.4.2, libedgetpu max variant). The CPU runs use four threads.

| Model | Edge TPU (ms) | CPU (ms) |
|---|---|---|
| inception_v1_224_quant | 4.39 | 88.80 |
| inception_v4_299_quant | 99.98 | 737.69 |
| mobilenet_v1_1.0_224_quant | 2.66 | 35.31 |
| mobilenet_v2_1.0_224_quant | 2.90 | 23.05 |
| ssd_mobilenet_v1_coco_quant_postprocess | 7.41 | 77.27 |
| ssd_mobilenet_v2_face_quant_postprocess | 6.18 | 57.79 |
