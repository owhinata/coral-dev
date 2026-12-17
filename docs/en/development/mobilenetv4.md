# MobileNetV4 Conv-S

An app for running Conv-S, the smallest [MobileNetV4](https://arxiv.org/abs/2404.10518) model, on the Edge TPU. It converts the pretrained model from [timm](https://huggingface.co/timm/mobilenetv4_conv_small.e2400_r224_in1k) to an int8 TFLite model on the PC, compiles it for the Edge TPU and copies it to the board.

Inference on the Edge TPU takes 1.74 ms, about 1.7 times as fast as MobileNet v2 (2.90 ms). Accuracy is on par with MobileNet v2 with the training-free conversion, and about 2 points higher with quantization-aware training (QAT) added (see [Results](#results)). The converted models are also checked in (see [Prebuilt models](#prebuilt)).

## Layout

| File | Content |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/CMakeLists.txt) | Environment, data download, conversion, compilation, deploy, ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/requirements.txt) | Conversion environment on the PC (PyTorch, timm, onnx2tf, TensorFlow) |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py) | Pretrained model → int8 TFLite |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/prepare_data.py) | ImageNetV2 → calibration and evaluation arrays |
| [src/evaluate.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/evaluate.py) | Top-1 accuracy (used on both the PC and the board) |
| [src/classify.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/classify.py) | Classifies one image on the board |
| [src/qat.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/qat.py) | Quantization-aware training (optional, runs on a machine with a GPU) |
| [src/fetch_coco.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/fetch_coco.py) | Downloads the training images for QAT (COCO) |
| [requirements-qat.txt](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/requirements-qat.txt) | Training environment for QAT |
| [models/](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/models) | Converted models |

## Prebuilt models {#prebuilt}

The models in [models/](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/models) can be used as they are, without running the conversion. Nothing like PyTorch is needed on the PC.

```bash
cmake -B build/mobilenetv4 -S apps/mobilenetv4
cmake --build build/mobilenetv4 --target deploy-prebuilt   # copy the models and scripts to the board
cmake --build build/mobilenetv4 --target run               # classify the sample image on the Edge TPU
```

| File | Content |
|---|---|
| `mobilenetv4_conv_small_quant.tflite` / `_edgetpu.tflite` | Training-free conversion ([channel equalisation](#equalize)) |
| `mobilenetv4_conv_small_qat_quant.tflite` / `_edgetpu.tflite` | Additionally fine-tuned with [QAT](#qat) |
| `imagenet_labels_1000.txt` | Labels (1000 classes) |

The original weights are timm's `mobilenetv4_conv_small.e2400_r224_in1k` (Apache-2.0). The following sections describe how to rebuild these models yourself.

## Prerequisites

- CMake 3.16 or later, Python 3.12, git, curl
- An internet connection. The first build downloads PyTorch / TensorFlow (several GB) and ImageNetV2 (1.2 GB)
- `~/.litert` (`ai-edge-litert` + PyCoral) on the board (see [LiteRT + PyCoral](../technical/litert_pycoral.md))

The conversion needs no GPU and takes a few minutes on the PC's CPU (only the optional [QAT](#qat) needs one).

## Build

```bash
cmake -B build/mobilenetv4 -S apps/mobilenetv4
cmake --build build/mobilenetv4                    # environment, data, conversion, compilation
cmake --build build/mobilenetv4 --target evaluate  # measure accuracy on the PC
```

This produces two files in `build/mobilenetv4/`.

- `mobilenetv4_conv_small_quant.tflite` — the int8 model (for the CPU)
- `mobilenetv4_conv_small_quant_edgetpu.tflite` — for the Edge TPU

The input is a 224×224 RGB image (uint8, raw pixel values) and the output is the 1000 ImageNet classes. Unlike the Coral models there is no leading `background` class; use `imagenet_labels_1000.txt` for the labels.

## Deploy and run

```bash
cmake --build build/mobilenetv4 --target deploy    # copy the models and scripts to the board
cmake --build build/mobilenetv4 --target run       # classify the sample image on the Edge TPU
cd build/mobilenetv4 && ctest -V -E accuracy       # classify on the Edge TPU and the CPU
```

Example output of `run`. The first inference is slower because the weights are written to the Edge TPU.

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

To measure accuracy on the board, copy the evaluation images (2000 images, about 300 MB) as well.

```bash
cmake --build build/mobilenetv4 --target deploy-eval
cd build/mobilenetv4 && ctest -V -R accuracy
```

Inference time can be measured with the [LiteRT benchmark](litert_benchmark.md).

```bash
# on the board
~/work/litert-benchmark/litert-benchmark.sh ~/work/mobilenetv4/mobilenetv4_conv_small_quant_edgetpu.tflite
```

## What the conversion does

[convert.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py) converts the model in three steps.

### 1. Fold the input normalisation

The timm model takes input normalised with a mean and a standard deviation. This normalisation is folded into the first convolution so that the model takes raw pixel values (0–255) ([`fold_input_norm`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py#L25)). Zero padding then pads with black instead of the mean colour, which changes the computation at the image border only; float accuracy stays practically the same (60.61% → 60.52%).

### 2. Equalise the channels of the residual streams {#equalize}

Quantized as it is, the model loses about 10 points of accuracy. The cause is the residual stream, the tensor that is accumulated across the blocks of a stage. A few of its channels span a far wider range than the rest (about 25 times the median), and because TFLite represents the whole tensor with a single 8-bit scale, the remaining channels lose their resolution.

So a factor `s` is chosen per channel: the outputs of the layers that write to the stream (the output side of each block) are divided by `s`, and the weights of the layers that read from it (the input side of the following blocks) are multiplied by `s` ([`equalize_streams`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py#L48)). There is no activation function in between, so the float result does not change. Only after quantization does every channel get enough resolution.

The factor is `s = (range of the channel / typical range) ^ alpha`. `alpha` is the strength of the equalisation; the default is 0.5.

| alpha | int8 Top-1 |
|---|---|
| 0 (no equalisation) | 50.71% |
| 0.5 (default) | 58.86% |
| 0.75 | 58.55% |
| 1.0 (fully equalised) | 57.77% |

`alpha` can be changed with `cmake -DEQ_ALPHA=<value>`. The same treatment was tried on the tensors inside the blocks, but it did not improve accuracy, so only the residual streams are equalised.

### 3. Conversion to TFLite and quantization

The model goes PyTorch → ONNX → SavedModel ([onnx2tf](https://github.com/PINTO0309/onnx2tf)) → TFLite and is fully integer-quantized by the TFLite converter ([`to_tflite`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py#L83)). Calibration uses 500 of the images taken two per class from ImageNetV2.

The quantized model consists only of `CONV_2D`, `DEPTHWISE_CONV_2D`, `ADD`, `PAD`, `MEAN`, `FULLY_CONNECTED`, and `QUANTIZE`; all 65 operations are mapped to the Edge TPU. The weights take 4.02 MiB and fit in the Edge TPU's SRAM.

## Quantization-aware training (QAT) {#qat}

[qat.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/qat.py) fine-tunes the model to win back more of the accuracy lost in the conversion. It is optional and runs on a machine with a GPU.

- **Starting point**: the same model `convert.py` quantizes (normalisation folded, residual streams equalised), with BatchNorm folded into the convolutions.
- **Simulated quantization**: the forward pass applies the same quantization as the TFLite converter (per-channel symmetric int8 weights, one 8-bit min/max range per activation tensor) ([`Net`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/qat.py#L106)). The backward pass goes straight through it.
- **Distillation**: the model is trained to reproduce the outputs of the original float model. No labels are needed, so the training images are COCO train2017 (about 117,000 images); ImageNet training data is not required.
- **Output**: ordinary float weights. The quantization itself is done by `convert.py`, as in the training-free case.

### Steps

Put the three scripts from `src/` and the arrays made by `prepare_data.py` on the training machine.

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

With `QAT_WEIGHTS` set, `mobilenetv4_conv_small_qat_quant.tflite` and `_edgetpu.tflite` are built as well and become part of the deploy and of ctest (`classify-qat-edgetpu`, `accuracy-qat-edgetpu`).

### Training progress

An example on a Ryzen AI Max+ 395 (Radeon 8060S, ROCm). The default two epochs (1832 steps, batch 128) took about 14 minutes at about 290 images per second.

| Point | Top-1 with simulated quantization |
|---|---|
| Before training | 58.94% |
| 400 steps | 59.67% |
| 800 steps | 59.84% |
| 1832 steps (end) | 60.17% |

Converting the final weights to TFLite gives 60.50%, close to the simulated value inside `qat.py`.

!!! note "PyTorch on Strix Halo (Radeon 8060S)"
    The `rocm6.4` wheels from pytorch.org and AMD's ROCm 6.4.4 wheels do not contain kernels for this GPU and did not work. What was verified to work are the Strix Halo nightly (`pip install --index-url https://rocm.nightlies.amd.com/v2/gfx1151/ torch torchvision`) and AMD's ROCm 7.2.4 wheels. The latter do not bundle ROCm itself, so the ROCm 7.2.4 runtime is needed separately.

## Edge TPU compiler {#edge-tpu}

As of December 2026 the Coral apt repository (`coral-edgetpu-stable` at `packages.cloud.google.com/apt`) returns 404, so the `edgetpu-compiler` package cannot be installed. This app uses version 16.0, the last one Google released. [Ultralytics](https://github.com/ultralytics/assets/releases/tag/v0.0.0) redistributes the unmodified contents of the `edgetpu-compiler` 16.0 Debian package and downloads it in its own Edge TPU export.

[cmake/edgetpu-compiler.cmake](https://github.com/owhinata/coral-dev/blob/77312fdc41de2d32296a4ea5cc14d89231e81845/cmake/edgetpu-compiler.cmake) downloads it once at configure time into `edgetpu/compiler/`, checks its SHA-256 and unpacks it. It sits outside `build/` so that deleting a build directory does not mean fetching it again (it is not tracked by git). It carries its own loader and libc, so neither apt nor sudo is needed.

Earlier versions used 14.1, which remains in the archived [google-coral/edgetpu](https://github.com/google-coral/edgetpu) repository. With either compiler every operation of this model runs on the Edge TPU and the accuracy on the board is the same. Inference takes 1.74 ms instead of 1.66 ms with 14.1.

## Results {#results}

Measured on the Coral Dev Board (Debian 13, kernel 7.3, LiteRT 2.4.2). Inference time is the `benchmark_model` average; accuracy is Top-1 on ImageNetV2.

| Model | Edge TPU (ms) | CPU, 4 threads (ms) | Top-1 (PC, 8000 images) | Top-1 (Edge TPU, 2000 images) |
|---|---|---|---|---|
| MobileNetV4 Conv-S (int8, QAT) | 1.74 | 13.01 | 60.50% | 59.20% |
| MobileNetV4 Conv-S (int8, training-free) | 1.74 | 13.13 | 58.86% | 57.25% |
| MobileNet v2 (int8, from Coral) | 2.90 | 23.05 | 58.54% | 56.15% |
| MobileNetV4 Conv-S (float) | — | — | 60.61% | — |

- ImageNetV2 scores more than 10 points below the original ImageNet validation set, so the numbers cannot be compared directly with the paper's 73.8%.
- On the PC the same 2000 images score 57.15% for the training-free model, 59.30% with QAT and 56.45% for MobileNet v2; each is within 0.3 points of its Edge TPU value.
- The standard error of Top-1 is about 0.55 points on 8000 images and about 1.1 points on 2000. For the training-free conversion, the int8 accuracy also varied between 58.6% and 59.7% depending on which images were used to choose the factors. The accuracy difference between the training-free model and MobileNet v2 is within the noise.
- With QAT the gap to the float model shrinks to 0.1 points, and the model is 2.0 points ahead of MobileNet v2 on the PC and 3.1 points on the Edge TPU.
