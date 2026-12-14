# MobileNetV4 Conv-S

An app for running Conv-S, the smallest [MobileNetV4](https://arxiv.org/abs/2404.10518) model, on the Edge TPU. It converts the pretrained model from [timm](https://huggingface.co/timm/mobilenetv4_conv_small.e2400_r224_in1k) to an int8 TFLite model on the PC, compiles it for the Edge TPU and copies it to the board.

Inference on the Edge TPU takes 1.67 ms, about 1.7 times as fast as MobileNet v2 (2.90 ms). Accuracy is on par with MobileNet v2 (see [Results](#results)).

## Layout

| File | Content |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/CMakeLists.txt) | Environment, data download, conversion, compilation, deploy, ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/requirements.txt) | Conversion environment on the PC (PyTorch, timm, onnx2tf, TensorFlow) |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/convert.py) | Pretrained model → int8 TFLite |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/prepare_data.py) | ImageNetV2 → calibration and evaluation arrays |
| [src/evaluate.py](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/evaluate.py) | Top-1 accuracy (used on both the PC and the board) |
| [src/classify.py](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/classify.py) | Classifies one image on the board |

## Prerequisites

- CMake 3.16 or later, Python 3.12, git, curl
- An internet connection. The first build downloads PyTorch / TensorFlow (several GB) and ImageNetV2 (1.2 GB)
- `~/.litert` (`ai-edge-litert` + PyCoral) on the board (see [LiteRT + PyCoral](../technical/litert_pycoral.md))

No GPU is needed. The conversion takes a few minutes on the PC's CPU.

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

[convert.py](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/convert.py) converts the model in three steps.

### 1. Fold the input normalisation

The timm model takes input normalised with a mean and a standard deviation. This normalisation is folded into the first convolution so that the model takes raw pixel values (0–255) ([`fold_input_norm`](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/convert.py#L23)). Zero padding then pads with black instead of the mean colour, which changes the computation at the image border only; float accuracy stays practically the same (60.61% → 60.52%).

### 2. Equalise the channels of the residual streams {#equalize}

Quantized as it is, the model loses about 10 points of accuracy. The cause is the residual stream, the tensor that is accumulated across the blocks of a stage. A few of its channels span a far wider range than the rest (about 25 times the median), and because TFLite represents the whole tensor with a single 8-bit scale, the remaining channels lose their resolution.

So a factor `s` is chosen per channel: the outputs of the layers that write to the stream (the output side of each block) are divided by `s`, and the weights of the layers that read from it (the input side of the following blocks) are multiplied by `s` ([`equalize_streams`](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/convert.py#L46)). There is no activation function in between, so the float result does not change. Only after quantization does every channel get enough resolution.

The factor is `s = (range of the channel / typical range) ^ alpha`. `alpha` is the strength of the equalisation; the default is 0.5.

| alpha | int8 Top-1 |
|---|---|
| 0 (no equalisation) | 50.71% |
| 0.5 (default) | 58.86% |
| 0.75 | 58.55% |
| 1.0 (fully equalised) | 57.77% |

`alpha` can be changed with `cmake -DEQ_ALPHA=<value>`. The same treatment was tried on the tensors inside the blocks, but it did not improve accuracy, so only the residual streams are equalised.

### 3. Conversion to TFLite and quantization

The model goes PyTorch → ONNX → SavedModel ([onnx2tf](https://github.com/PINTO0309/onnx2tf)) → TFLite and is fully integer-quantized by the TFLite converter ([`to_tflite`](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/convert.py#L81)). Calibration uses 500 of the images taken two per class from ImageNetV2.

The quantized model consists only of `CONV_2D`, `DEPTHWISE_CONV_2D`, `ADD`, `PAD`, `MEAN`, `FULLY_CONNECTED`, and `QUANTIZE`; all 65 operations are mapped to the Edge TPU. The weights take 4.02 MiB and fit in the Edge TPU's SRAM.

## Edge TPU compiler

As of December 2026 the Coral apt repository (`coral-edgetpu-stable` at `packages.cloud.google.com/apt`) returns 404, so the `edgetpu-compiler` package cannot be installed. This app fetches the version 14.1 binary that remains in the archived [google-coral/edgetpu](https://github.com/google-coral/edgetpu) repository, at a pinned commit ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/CMakeLists.txt#L23)). It is older than the 16.0 that apt used to distribute, but it compiles this model without problems and the result runs with the board's libedgetpu (runtime version 14).

## Results {#results}

Measured on the Coral Dev Board (Debian 13, kernel 7.3, LiteRT 2.4.2). Inference time is the `benchmark_model` average; accuracy is Top-1 on ImageNetV2.

| Model | Edge TPU (ms) | CPU, 4 threads (ms) | Top-1 (PC, 8000 images) | Top-1 (Edge TPU, 2000 images) |
|---|---|---|---|---|
| MobileNetV4 Conv-S (int8) | 1.67 | 13.13 | 58.86% | 57.25% |
| MobileNet v2 (int8, from Coral) | 2.90 | 23.05 | 58.54% | — |
| MobileNetV4 Conv-S (float) | — | — | 60.61% | — |

- ImageNetV2 scores more than 10 points below the original ImageNet validation set, so the numbers cannot be compared directly with the paper's 73.8%.
- The same 2000 images score 57.15% on the PC, which matches the 57.25% on the Edge TPU. MobileNet v2 scores 56.45% on these 2000 images.
- The standard error of Top-1 on 8000 images is about 0.55 points, and the int8 accuracy varied between 58.6% and 59.7% depending on which images were used to choose the factors. The accuracy difference from MobileNet v2 is within the noise.
- Quantization-aware training (QAT), tried as distillation on COCO images, raised the accuracy to 60.12% (+0.4 points over 59.74% without training under the same conditions). The gain is small, so it is not part of this app.
