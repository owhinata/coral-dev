# LiteRT Benchmark

This app makes [`benchmark_model`](https://github.com/google-ai-edge/LiteRT/tree/v2.4.2/tflite/tools/benchmark), the benchmark tool that comes with LiteRT, available on the board. It measures the inference time of a single model on the Edge TPU and on the CPU (XNNPACK) without using Python.

Unlike the [pycoral benchmark](pycoral_benchmark.md), the measurement runs entirely in a C++ program, and all `benchmark_model` options, such as the thread count and per-operator profiling, are available unchanged.

## Layout

| File | Description |
|---|---|
| [edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt#L323-L331) | The `benchmark` target cross-builds `benchmark_model` |
| [apps/litert-benchmark/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/litert-benchmark/CMakeLists.txt) | Builds `benchmark_model`, downloads the models, and defines the deploy target and the ctest tests |
| [apps/litert-benchmark/src/litert-benchmark.sh](https://github.com/owhinata/coral-dev/blob/fcfd2bf99ba25c524cbbf6d5caa677b9708923f9/apps/litert-benchmark/src/litert-benchmark.sh) | Script that measures several models in sequence and prints the results as a table |

`benchmark_model` is built from the same LiteRT build (with XNNPACK) as libedgetpu and PyCoral. Building `apps/litert-benchmark` builds the `benchmark` target of `build/edgetpu`. In a measurement on 2026-12-24, with the sources already fetched, building the default targets of `build/edgetpu` (libedgetpu, LiteRT, and the packages) took 3 minutes 52 seconds. The build time of the `benchmark` target has not been measured. If `build/edgetpu` is not configured yet, configuring `apps/litert-benchmark` also configures `build/edgetpu`. The Edge TPU is used as an external delegate: pass `libedgetpu.so.1` to `--external_delegate_path`.

## Prerequisites

- `libedgetpu1-std` or `libedgetpu1-max` installed on the board (see [LiteRT + PyCoral](../technical/litert_pycoral.md))
- Docker usable on the PC. The cross-compiler, CMake, Ninja and git are in the container (see [App Build Environment](../setup/getting_started.md#cross-compiler)). When the app is configured, `cmake/edgetpu-build.cmake` configures the `edgetpu/` project, which builds `benchmark_model`, in the same container. That project fetches its sources with git
- Internet access. The first configuration and build use it to download the models, to create the Docker image, and to fetch the sources that the `edgetpu/` build uses (LiteRT and others)

## Build and deploy

```bash
source apps/coral.sh                                                      # once per shell
coral cmake -G Ninja -S apps/litert-benchmark -B build/litert-benchmark   # download the models
coral cmake --build build/litert-benchmark                                # build benchmark_model
coral cmake --build build/litert-benchmark --target deploy                # transfer to ~/work/litert-benchmark/ on the board
```

The models are the same six as in the pycoral benchmark. Each has a CPU version and an Edge TPU version.

## Run

```bash
coral cmake --build build/litert-benchmark --target run         # run all models on the Edge TPU
coral ctest --test-dir build/litert-benchmark -V                # both Edge TPU and CPU
coral ctest --test-dir build/litert-benchmark -V -L edgetpu     # Edge TPU only
```

You can also run the script directly on the board.

```bash
cd ~/work/litert-benchmark
./litert-benchmark.sh                          # run all models on the Edge TPU
./litert-benchmark.sh --device cpu --threads 4 # run all models on the CPU
./litert-benchmark.sh --device cpu --threads 1 mobilenet_v2_1.0_224_quant.tflite
```

| Option | Default | Meaning |
|---|---|---|
| `--device edgetpu\|cpu` | `edgetpu` | `edgetpu` runs `*_edgetpu.tflite` on the Edge TPU; `cpu` runs the plain models on the CPU |
| `--threads N` | 4 | Number of CPU threads |
| `--runs N` | 50 | Minimum number of measured runs |

### Using benchmark_model directly

To use an option that the script does not have, run `benchmark_model` directly with that option. `./benchmark_model --help` lists the options.

```bash
# Edge TPU
./benchmark_model --graph=mobilenet_v2_1.0_224_quant_edgetpu.tflite \
    --external_delegate_path=/usr/lib/aarch64-linux-gnu/libedgetpu.so.1

# CPU, with per-operator profiling
./benchmark_model --graph=mobilenet_v2_1.0_224_quant.tflite \
    --num_threads=4 --enable_op_profiling=true
```

The CMake build of `benchmark_model` does not support output that uses protobuf. For example, `--result_file_path`, which writes the results to a file, is not available.

## Results

Measurement conditions: Coral Dev Board (i.MX 8M Quad), Debian 13, kernel 7.3, LiteRT 2.4.2, and the max variant of libedgetpu. The values in the table are the average inference time that `benchmark_model` reported (`Inference (avg)`). They do not include model initialization (`Init`) or the first inference (`First inference`). The CPU measurements used four threads.

| Model | Edge TPU inference time (ms) | CPU inference time (ms) |
|---|---|---|
| inception_v1_224_quant | 4.39 | 88.80 |
| inception_v4_299_quant | 99.98 | 737.69 |
| mobilenet_v1_1.0_224_quant | 2.66 | 35.31 |
| mobilenet_v2_1.0_224_quant | 2.90 | 23.05 |
| ssd_mobilenet_v1_coco_quant_postprocess | 7.41 | 77.27 |
| ssd_mobilenet_v2_face_quant_postprocess | 6.18 | 57.79 |
