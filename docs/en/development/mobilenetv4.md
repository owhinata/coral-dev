# MobileNetV4 Conv-S

This app runs Conv-S, the smallest [MobileNetV4](https://arxiv.org/abs/2404.10518) model, on the Edge TPU. It converts the pretrained model from [timm](https://huggingface.co/timm/mobilenetv4_conv_small.e2400_r224_in1k) to an int8 TFLite model on the PC, compiles it for the Edge TPU and transfers it to the board.

In the measurements, the Edge TPU inference time was 1.74 ms, which is about 1.7 times as fast as MobileNet v2 (2.90 ms). With the training-free conversion, Top-1 accuracy was on par with MobileNet v2. With quantization-aware training (QAT) added, it was about 2 points higher than MobileNet v2 ([Results](#results)). The converted models are also included in the repository ([Prebuilt models](#prebuilt)).

## Layout

| File | Content |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/mobilenetv4/CMakeLists.txt) | Conversion environment, data download, conversion, compilation, deployment, ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/requirements.txt) | Conversion environment on the PC (PyTorch, timm, onnx2tf, TensorFlow) |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py) | Pretrained model → int8 TFLite model |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/prepare_data.py) | ImageNetV2 → calibration and evaluation arrays |
| [src/evaluate.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/evaluate.py) | Measures Top-1 accuracy (used on both the PC and the board) |
| [src/classify.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/classify.py) | Classifies one image on the board |
| [src/qat.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/qat.py) | Quantization-aware training (QAT). Optional, runs on a machine with a GPU |
| [src/fetch_coco.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/fetch_coco.py) | Downloads the training images for QAT (COCO) |
| [requirements-qat.txt](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/requirements-qat.txt) | Training environment for QAT |
| [models/](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/models) | Converted models |

## Prebuilt models {#prebuilt}

You can use the models in [models/](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/models) as they are, without running the conversion. In that case, the PC does not need PyTorch or the rest of the conversion environment.

```bash
cmake -B build/mobilenetv4 -S apps/mobilenetv4
cmake --build build/mobilenetv4 --target deploy-prebuilt   # transfer the models and scripts to the board
# classify the sample image on the Edge TPU
scripts/run.sh 'cd ~/work/mobilenetv4 && ~/.litert/bin/python classify.py --labels imagenet_labels_1000.txt --input parrot.jpg --model mobilenetv4_conv_small_quant_edgetpu.tflite'
```

Run the `scripts/run.sh` command in the root of the repository. What it runs on the board is the same as the command that the `run` target runs ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/mobilenetv4/CMakeLists.txt#L141-L142)).

`run`, `deploy` and ctest build the `model` target. Therefore, they create the conversion environment and convert the model. To use only the prebuilt models, do not use them, and run the command above instead.

| File | Content |
|---|---|
| `mobilenetv4_conv_small_quant.tflite` / `_edgetpu.tflite` | Training-free conversion (with [channel equalization](#equalize)) |
| `mobilenetv4_conv_small_qat_quant.tflite` / `_edgetpu.tflite` | Additionally fine-tuned with [QAT](#qat) |
| `imagenet_labels_1000.txt` | Labels (1000 classes) |

The original weights are timm's `mobilenetv4_conv_small.e2400_r224_in1k` (Apache-2.0). The following sections describe how to rebuild these models.

## Prerequisites

- A PC running x86-64 Linux. The Edge TPU compiler is an amd64 binary, and it runs on the PC when CMake configures the project and during the conversion
- CMake 3.19 or later, Python 3.12, git, curl
- Internet access. The first build downloads PyTorch / TensorFlow (several GB) and ImageNetV2 (1.2 GB)
- `~/.litert` (`ai-edge-litert` + PyCoral) installed on the board (see [LiteRT + PyCoral](../technical/litert_pycoral.md))

This app converts the model with Python on the PC. Therefore, it is configured and built with `cmake` on the PC, without the `coral` command ([App Build Environment](../setup/getting_started.md#cross-compiler)). `deploy`, `run` and ctest connect from the PC to the board with mdt's SSH key.

The conversion does not need a GPU. It runs on the PC's CPU and finishes in a few minutes. Only [QAT](#qat), which is optional, needs a GPU.

## Build

```bash
cmake -B build/mobilenetv4 -S apps/mobilenetv4
cmake --build build/mobilenetv4                    # environment, data, conversion, compilation
cmake --build build/mobilenetv4 --target evaluate  # measure accuracy on the PC
```

The build generates the following two files in `build/mobilenetv4/`.

- `mobilenetv4_conv_small_quant.tflite` — the int8 model (for the CPU)
- `mobilenetv4_conv_small_quant_edgetpu.tflite` — the model for the Edge TPU

The input is a 224 × 224 RGB image (uint8, unnormalized pixel values), and the output is the 1000 ImageNet classes. Unlike the models that Coral distributes, there is no leading `background` class. Use `imagenet_labels_1000.txt` for the labels.

## Deploy and run

```bash
cmake --build build/mobilenetv4 --target deploy    # transfer the models and scripts to the board
cmake --build build/mobilenetv4 --target run       # classify the sample image on the Edge TPU
cd build/mobilenetv4 && ctest -V -E accuracy       # classify on the Edge TPU and the CPU
```

ctest first transfers the files with the test `deploy` (which runs the `deploy` target) and then runs each test. Besides the output, each test also checks that the exit status of the command is 0.

The following is an example of the output of `run`. The first 5 lines are the times of the individual inferences (`invoke()`). The first inference includes writing the weights to the Edge TPU, so it takes longer than the later ones. The last 3 lines are the 3 most probable classes and their probabilities.

```
12.98 ms
1.62 ms
1.59 ms
1.59 ms
1.59 ms
macaw: 0.88056
lorikeet: 0.02534
bee eater: 0.00282
```

To measure accuracy on the board, also transfer the evaluation images (2000 images, about 300 MB) to the board.

```bash
cmake --build build/mobilenetv4 --target deploy-eval
cd build/mobilenetv4 && ctest -V -R accuracy
```

You can measure the inference time with the [LiteRT benchmark](litert_benchmark.md).

```bash
# on the board
~/work/litert-benchmark/litert-benchmark.sh ~/work/mobilenetv4/mobilenetv4_conv_small_quant_edgetpu.tflite
```

## What the conversion does

[convert.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py) converts the model in the following three steps.

### 1. Fold the input normalization

The timm model takes input normalized with a mean and a standard deviation. The script folds this normalization into the first convolution so that the model takes raw pixel values (0–255) ([`fold_input_norm`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py#L25)). After the folding, zero padding corresponds to black instead of the mean color, so only the computation at the image border changes. In the measurement, the Top-1 accuracy of the float model went from 60.61 % to 60.52 %, practically unchanged.

### 2. Equalize the channels of the residual streams {#equalize}

Quantized as it is, the model lost about 10 points of Top-1 accuracy. The cause is the residual stream, the tensor that accumulates the outputs of the blocks of a stage. A few of its channels span a far wider range of values than the rest (about 25 times the median). TFLite represents the whole tensor with a single 8-bit scale, so the remaining channels do not get enough resolution.

The script therefore chooses a factor `s` for each channel and equalizes the value ranges of the channels. It divides the outputs of the layers that write to the stream (the output side of each block) by `s`, and multiplies the weights of the layers that read from it (the input side of the following blocks) by `s` ([`equalize_streams`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py#L48)). There is no activation function between the two layers, so the float result does not change. Only the quantized result changes: every channel gets enough resolution.

The factor is `s = (range of the channel / typical range) ^ alpha`. `alpha` is the strength of the equalization, and the default is 0.5.

| alpha | Top-1 accuracy of the int8 model |
|---|---|
| 0 (no equalization) | 50.71 % |
| 0.5 (default) | 58.86 % |
| 0.75 | 58.55 % |
| 1.0 (full equalization) | 57.77 % |

`alpha` can be changed with `cmake -DEQ_ALPHA=<value>`. The same processing was tried on the tensors inside the blocks, but it did not improve accuracy. Therefore, only the residual streams are equalized.

### 3. Conversion to TFLite and quantization

The model is converted in the order PyTorch → ONNX → SavedModel ([onnx2tf](https://github.com/PINTO0309/onnx2tf)) → TFLite, and the TFLite converter applies full-integer quantization ([`to_tflite`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py#L83)). Calibration (the process that determines the value ranges for quantization) uses 500 of the images selected two per class from ImageNetV2.

The quantized model contains only `CONV_2D`, `DEPTHWISE_CONV_2D`, `ADD`, `PAD`, `MEAN`, `FULLY_CONNECTED` and `QUANTIZE` operations. All 65 operations are mapped to the Edge TPU. The weights take 4.02 MiB and fit in the Edge TPU's SRAM.

## Quantization-aware training (QAT) {#qat}

[qat.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/qat.py) fine-tunes the model to recover more of the accuracy lost in the conversion. It is optional and runs on a machine with a GPU.

- **Starting point**: training starts from the same model that `convert.py` quantizes (input normalization folded, residual streams equalized), with BatchNorm folded into the convolutions.
- **Fake quantization**: the forward pass applies the same quantization as the TFLite converter (per-channel symmetric int8 weights, one 8-bit min/max range per activation tensor) ([`Net`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/qat.py#L106)). The backward pass treats the quantization as the identity function and passes the gradients through unchanged (straight-through estimator).
- **Distillation**: the model is trained to reproduce the outputs of the original float model. This needs no labels, so the training images are COCO train2017 (about 117,000 images). ImageNet training data is not required.
- **Output**: ordinary float weights. As in the training-free case, `convert.py` performs the quantization.

### Steps

Copy the three scripts from `src/` and the arrays created by `prepare_data.py` to the training machine.

```bash
# from the PC to the training machine
scp apps/mobilenetv4/src/{qat,convert,fetch_coco}.py apps/mobilenetv4/requirements-qat.txt <host>:mnv4/
scp build/mobilenetv4/data/{calib_uint8,eval_uint8,eval_labels}.npy <host>:mnv4/data/

# on the training machine (install PyTorch for the GPU first)
cd mnv4
pip install -r requirements-qat.txt
python fetch_coco.py coco                       # COCO train2017, 18 GB
python qat.py --images coco --data data --out qat.pt

# back on the PC: convert, compile, deploy
scp <host>:mnv4/qat.pt build/mobilenetv4/qat.pt
cmake -B build/mobilenetv4 -S apps/mobilenetv4 -DQAT_WEIGHTS=$PWD/build/mobilenetv4/qat.pt
cmake --build build/mobilenetv4
cmake --build build/mobilenetv4 --target evaluate
cmake --build build/mobilenetv4 --target deploy
```

With `QAT_WEIGHTS` set, the build also produces `mobilenetv4_conv_small_qat_quant.tflite` and `_edgetpu.tflite`. These two models are included in the deployment and in ctest (`classify-qat-edgetpu`, `accuracy-qat-edgetpu`).

### Training progress

The following is an example from a run on a Ryzen AI Max+ 395 (Radeon 8060S, ROCm). Training for the default two epochs (1832 steps, batch size 128) took about 14 minutes, at about 290 images per second.

| Point | Top-1 accuracy with fake quantization |
|---|---|
| Before training | 58.94 % |
| 400 steps | 59.67 % |
| 800 steps | 59.84 % |
| 1832 steps (end) | 60.17 % |

The model converted to TFLite and quantized from the final weights had a Top-1 accuracy of 60.50 %, close to the value with fake quantization in `qat.py`.

!!! note "PyTorch on Strix Halo (Radeon 8060S)"
    The `rocm6.4` wheels from pytorch.org and the wheels that AMD distributes for ROCm 6.4.4 do not contain kernels for this GPU and did not work. The wheels verified to work are the Strix Halo nightly (`pip install --index-url https://rocm.nightlies.amd.com/v2/gfx1151/ torch torchvision`) and the wheels that AMD distributes for ROCm 7.2.4. The ROCm 7.2.4 wheels do not bundle ROCm itself, so the ROCm 7.2.4 runtime must be installed separately.

## Edge TPU compiler {#edge-tpu}

As of December 2026, the Coral apt repository (`coral-edgetpu-stable` at `packages.cloud.google.com/apt`) returns 404, so the `edgetpu-compiler` package is not available. This app uses version 16.0, the last version that Google released. [Ultralytics](https://github.com/ultralytics/assets/releases/tag/v0.0.0) redistributes the unmodified contents of the `edgetpu-compiler` 16.0 Debian package. Ultralytics also downloads this file in its own Edge TPU export.

[cmake/edgetpu-compiler.cmake](https://github.com/owhinata/coral-dev/blob/77312fdc41de2d32296a4ea5cc14d89231e81845/cmake/edgetpu-compiler.cmake) downloads the archive once, at CMake configure time, verifies its SHA-256 and extracts it into `edgetpu/compiler/`. The directory is outside `build/` so that deleting a build directory does not require downloading the compiler again (git does not track this directory). The compiler bundles its own loader and libc, so it needs neither apt nor sudo.

Earlier, the app used 14.1, which remains in the archived [google-coral/edgetpu](https://github.com/google-coral/edgetpu) repository. With both 14.1 and 16.0, every operation of this model was mapped to the Edge TPU, and the accuracy on the board was the same. The Edge TPU inference time increased from 1.66 ms with 14.1 to 1.74 ms with 16.0.

## Results {#results}

Measurement conditions: Coral Dev Board (Debian 13, kernel 7.3, LiteRT 2.4.2). The inference time is the average reported by `benchmark_model`, and the accuracy is Top-1 on ImageNetV2.

| Model | Edge TPU inference time (ms) | CPU inference time (4 threads, ms) | Top-1 (PC, 8000 images) | Top-1 (Edge TPU, 2000 images) |
|---|---|---|---|---|
| MobileNetV4 Conv-S (int8, QAT) | 1.74 | 13.01 | 60.50 % | 59.20 % |
| MobileNetV4 Conv-S (int8, training-free) | 1.74 | 13.13 | 58.86 % | 57.25 % |
| MobileNet v2 (int8, distributed by Coral) | 2.90 | 23.05 | 58.54 % | 56.15 % |
| MobileNetV4 Conv-S (before quantization, floating point) | — | — | 60.61 % | — |

- ImageNetV2 gives accuracy more than 10 points lower than the original ImageNet validation set. The values in this table therefore cannot be compared directly with the value in the paper (73.8 %).
- Evaluated on the PC, the same 2000 images gave 57.15 % for the training-free model, 59.30 % for the QAT model and 56.45 % for MobileNet v2. For every model, the difference from the value on the Edge TPU was within 0.3 points.
- The standard error of Top-1 is about 0.55 points on 8000 images and about 1.1 points on 2000 images. With the training-free conversion, the accuracy of the int8 model also varied between 58.6 % and 59.7 % depending on which images were used to choose the factors. The accuracy difference between the training-free model and MobileNet v2 is within this error.
- For the QAT model, the gap to the model before quantization (floating point) narrowed to 0.1 points. Compared with MobileNet v2, it was 2.0 points higher on the PC and 3.1 points higher on the Edge TPU.
