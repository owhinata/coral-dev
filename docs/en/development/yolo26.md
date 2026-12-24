# YOLO26n

This app runs YOLO26n, the smallest model of [Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/), on the Edge TPU. It converts the pretrained model into a single int8 TFLite model on the PC, compiles it for the Edge TPU and transfers it to the board.

YOLO26n has two attention blocks. Edge TPU Compiler 16.0 also maps the attention operations (matrix multiplication and softmax) to the Edge TPU, so the whole model, including the attention blocks, runs on the Edge TPU. In the measurement, at the default input size of 480 × 480, the detection time (inference on the Edge TPU plus post-processing in Python) was about 25 ms per image. This fits within the frame period (33.3 ms) of camera video at 30 fps ([Results](#results)).

!!! warning "License"
    The Ultralytics code and pretrained weights are licensed under AGPL-3.0. The same license applies to models converted from them, so this repository does not contain converted models. The models are generated only in the build directory.

## Layout

| File | Content |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/yolo26/CMakeLists.txt) | Environment setup, data download, conversion, compilation, deployment, ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/requirements.txt) | Conversion environment on the PC (PyTorch, Ultralytics, TensorFlow) |
| [src/model.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py) | The restructured model (convolution-only segments + attention) and fake quantization |
| [src/onnx_tf.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/onnx_tf.py) | ONNX → TensorFlow conversion (for convolution-only graphs) |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py) | Pretrained model → a single int8 TFLite model (including the attention) |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/prepare_data.py) | COCO → arrays for calibration (the step that determines the quantization ranges) and for evaluation |
| [src/yolo26.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py) | Runtime (model execution and post-processing), used on both the board and the PC |
| [src/detect.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/detect.py) | Detects objects in one image on the board |
| [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_detect.py) | App that detects objects in the camera video with [edgetpuvision](edgetpuvision.md) |
| [src/edgetpuvision_counter.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_counter.py) / [tracker.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/tracker.py) / [counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/counter.py) | App that counts objects crossing a line ([Counting objects](#counter)) |
| [src/object_blurrer.py](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py) | App that streams the video with people hidden by a mosaic ([Hiding people](#blur)) |
| [src/head_faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/head_faces.py) / [faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/faces.py) | App that streams the video with cartoon faces drawn over the heads ([Putting cartoon faces over heads](#faces)) |
| [src/edgetpuvision_gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/edgetpuvision_gym.py) / [gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/gym.py) | App that counts workout repetitions with pose estimation ([Counting workouts](#gym)) |
| [src/board_eval.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/board_eval.py) | Runs detection on all the evaluation images on the board |
| [src/evaluate.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/evaluate.py) / [coco.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/coco.py) | mAP measurement (PC) |
| [src/qat.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/qat.py) | Quantization-aware training (QAT). Runs on a machine with a GPU (optional) |
| [src/fetch_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/fetch_heads.py) / [prepare_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/prepare_heads.py) / [train_head.sh](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/train_head.sh) | Data download and training for the head detector ([Training a head detector](#head), optional) |
| [requirements-qat.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/requirements-qat.txt) | Training environment for QAT |

## Prerequisites

- A PC running x86-64 Linux. The Edge TPU compiler is an amd64 binary, and it runs on the PC when CMake configures the project and during the conversion
- CMake 3.19 or later, Python 3.12, git, curl, unzip
- Internet access. The first build downloads PyTorch / TensorFlow (several GB), part of COCO 2017 (1.5 GB), its annotations (250 MB) and the YOLO26n weights
- `~/.litert` (`ai-edge-litert` + PyCoral) installed on the board (see [LiteRT + PyCoral](../technical/litert_pycoral.md))

This app converts the models with Python on the PC. Therefore, it is configured and built with `cmake` on the PC, without the `coral` command ([App Build Environment](../setup/getting_started.md#cross-compiler)). `deploy`, `run` and ctest connect from the PC to the board with mdt's SSH key. The commands on this page that start with `coral` (deploying [edgetpuvision](edgetpuvision.md)) run in the container (run `source apps/coral.sh` once per shell first).

The conversion does not need a GPU and takes a few minutes on the PC's CPU (only the optional [QAT](#qat) needs a GPU).

## Build

```bash
cmake -B build/yolo26 -S apps/yolo26
cmake --build build/yolo26                    # environment setup, data download, conversion, compilation
cmake --build build/yolo26 --target evaluate  # measure the mAP on the PC (4952 images, a few minutes)
```

The build generates the following files in `build/yolo26/`.

- `yolo26n_480.tflite` — int8 model (for the CPU)
- `yolo26n_480_edgetpu.tflite` — model for the Edge TPU
- `yolo26n_480.json` — mapping of the output tensors
- `yolo26n-pose_480.tflite`, `yolo26n-pose_480_edgetpu.tflite`, `yolo26n-pose_480.json` — the pose estimation model YOLO26n-pose ([Counting workouts](#gym))

You can change the input size with `cmake -DSIZE=<value>` (a multiple of 32). The default is 480, and 320 and 512 have also been tested ([Input size](#size)).

## Deploy and run

```bash
cmake --build build/yolo26 --target deploy    # transfer the models and scripts to the board
cmake --build build/yolo26 --target run       # run detection on a sample image on the Edge TPU
cd build/yolo26 && ctest -V                   # run detection on the Edge TPU and on the CPU
```

ctest first transfers the files with the test `deploy` (which runs the `deploy` target) and then runs each test. Besides the output, each test also checks that the exit status of the command is 0.

The following is example output of `run`. The first run is slower because it includes the time to write the weights to the Edge TPU. The first value on each line is the detection time (inference + post-processing), and the values in parentheses are its breakdown (`inference` is inference, `decode` is post-processing).

```
36.2 ms  (inference 34.3, decode 1.8)
24.8 ms  (inference 23.3, decode 1.5)
24.8 ms  (inference 23.4, decode 1.4)
24.8 ms  (inference 23.4, decode 1.4)
24.8 ms  (inference 23.4, decode 1.4)
person: 0.97 [1, 16, 512, 598]
tie: 0.31 [218, 409, 300, 533]
```

The image with the detection results drawn on it is saved as `~/work/yolo26/result.jpg` on the board. To try another image, run the following on the board. With `--cpu`, it runs the int8 model on the CPU ([Running on the CPU](#cpu)).

```bash
cd ~/work/yolo26
~/.litert/bin/python detect.py --model yolo26n_480 --input <image> --output result.jpg
```

To use the model from your own program, use [`Detector`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L74).

```python
from PIL import Image
from yolo26 import Detector, letterbox

det = Detector('yolo26n_480')                    # Edge TPU; edgetpu=False for the CPU
image, scale, pad_x, pad_y = letterbox(Image.open('input.jpg'), det.size)
for x1, y1, x2, y2, score, cls in det.detect(image, conf=0.25):
    ...                                          # coordinates are pixels of the model input (480 × 480)
```

### Accuracy on the board

Transfer the evaluation images (500 images, about 150 MB) to the board, and the PC evaluates the detection results that the board outputs. You do not need to install `pycocotools` on the board.

```bash
cmake --build build/yolo26 --target deploy-eval
cmake --build build/yolo26 --target evaluate-board
```

## What the conversion does

### 1. Cut into segments around the attention {#split}

YOLO26n applies self-attention twice (layers 10 and 22) to the stride-32 feature map (15 × 15 at input size 480). This app splits the model into three segments before and after the attention blocks. It converts each segment to TensorFlow as a convolution-only graph (steps 2 and 3). It writes the attention directly in TensorFlow and finally joins everything into a single model ([`QSplit`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L152), [convert.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py#L91)).

```
Segment A : image → f4, f6, a10, b10, q10, k10, v10, pev10
Attention : s10 = v10 × softmax(q10・k10) + pev10
Segment B : f4, f6, a10, b10, s10 → box8, cls8, box16, cls16, cc22, bn22, q22, k22, v22, pev22
Attention : s22 = v22 × softmax(q22・k22) + pev22
Segment C : cc22, bn22, s22 → box32, cls32
```

- `q`, `k` and `v` are the query, key and value at each position, and `pev` is the positional term. The attention covers 225 positions (at input size 480) × 2 heads.
- The attention is written with only `RESHAPE`, `TRANSPOSE`, `BATCH_MATMUL` and `SOFTMAX` ([`attention`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py#L47)). Compiler 16.0 maps all of them to the Edge TPU.
- The original model outputs `q`, `k` and `v` together from one convolution and then slices that output. Instead of slicing, this app outputs `q`, `k` and `v` from separate convolutions (the same method as step 2, [`tpu_parts`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L280)). The attention scale 1/√d is folded into the weights of the `q` convolution.
- `box*` / `cls*` are the head outputs for strides 8, 16 and 32. `box*` holds the distances to the four edges of the bounding box, and `cls*` holds the confidence scores of the 80 classes.
- In a measurement at input size 320, removing the attention without retraining lowered the float mAP from 29.6 to 18.6. The attention therefore has to stay.

!!! note "The earlier implementation (compiler 14.1)"
    Compiler 14.1 cannot map the attention to the Edge TPU, and compiling the whole model failed with an internal error. The earlier implementation therefore used three separate Edge TPU models for the segments and computed the attention on the board's CPU with LiteRT. Its detection time was about 17 ms per image (14.5 ms for the three segments, 1.3 ms for the attention, 1.5 ms for post-processing), and the single-model implementation reduced it to about 12 ms (both at input size 320). At input size 512, the attention alone took 6.5 ms on the CPU.

### 2. Replace tensor slices by convolutions

The original model frequently splits the output of a convolution in two along the channel axis (`chunk` / `split`). In TFLite, this becomes `STRIDED_SLICE` or `SPLIT`, which prevents mapping to the Edge TPU. This app replaces the convolution before the split with two convolutions: one that outputs only the first half of the channels and one that outputs only the second half ([`part`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L115)). The computed result is the same.

### 3. Translate ONNX to TensorFlow with our own code

When [onnx2tf](https://github.com/PINTO0309/onnx2tf) converts the model, it inserts `TRANSPOSE` operations around concatenations. The Edge TPU compiler (both 14.1 and 16.0) assigns every operation after the first `TRANSPOSE` to the CPU. The segments use only nine kinds of operations, so this app has a small converter of its own that builds every tensor in NHWC from the start ([onnx_tf.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/onnx_tf.py)). The segments converted with it contain no `TRANSPOSE` at all. The attention is written in TensorFlow without going through ONNX, so this converter handles only the convolution segments.

Ultralytics' export (`yolo export format=edgetpu`, which uses onnx2tf) also maps the attention to the Edge TPU at input sizes 320 and 512. However, the exported model has 350 convolutions (this app: 107) and also contains operations such as `STRIDED_SLICE`. As a result, its inference time on the board was 27.3 ms at 320 and 64.7 ms at 512 (this app: 10.5 ms and 27.7 ms).

Upsampling uses `tf.compat.v1.image.resize_nearest_neighbor`. The `RESIZE_NEAREST_NEIGHBOR` that `tf.image.resize` generates has a newer operation version, and compiler 14.1 rejected it.

### 4. Quantize the weights per output channel {#per-channel}

As the TFLite converter does by default, this app quantizes the convolution weights with a separate scale for each output channel ([convert.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py#L106-L111)).

Even within one convolution, the magnitude of the weights after BatchNorm folding differs widely between output channels (in YOLO26n, the ratio between the channel with the largest magnitude and the one with the smallest is 6 in the median convolution and up to 142). With a single scale per weight tensor, channels with small weights can use only a small part of the 255 levels. Of all 10,340 channels, 12 % got fewer than 16 of the 127 levels, and in the depthwise convolutions of the head that outputs the classes, half of the channels got 3 to 4 levels. With a scale per output channel, every channel can use all the levels.

The following table shows the mAP50-95 measured on the board's Edge TPU with the 500 evaluation images.

| Weight scale | mAP50-95 (%) at input size 320 | mAP50-95 (%) at input size 512 |
|---|---|---|
| Per tensor | 29.41 | 35.79 |
| Per output channel (this app) | 31.17 | 37.87 |

!!! note "With compiler 14.1"
    Compiler 14.1, used earlier, can compile a model with a scale per output channel. However, the results computed on the Edge TPU differed widely from those on the CPU (by up to 187 levels in the class outputs), and objects that do not exist were detected (the mAP50-95 was 26.65 with the earlier three-segment implementation and 30.94 on the CPU). While it used 14.1, the app therefore quantized the weights per tensor and recovered part of the lost accuracy with [QAT](#qat). With 16.0, the Edge TPU results nearly match those of the CPU.

### 5. Post-processing

The YOLO26 head is trained to output exactly one bounding box per object. NMS is not needed, and the post-processing only selects the boxes in descending order of score ([`Detector.detect`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L130)). It compares the class scores with the confidence threshold as uint8 values, and converts only the positions at or above the threshold to float.

The Edge TPU compiler reorders the model's outputs and removes their names. `convert.py` therefore records the shape, scale and zero point of each output in the JSON file, and the runtime identifies the outputs by those three values ([`Detector.find`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L102)).

The operations after quantization are `CONV_2D`, `DEPTHWISE_CONV_2D`, `LOGISTIC`, `MUL`, `ADD`, `CONCATENATION`, `MAX_POOL_2D`, `RESIZE_NEAREST_NEIGHBOR`, `PAD` and `QUANTIZE` (the segments), and `RESHAPE`, `TRANSPOSE`, `BATCH_MATMUL` and `SOFTMAX` (the attention). All 392 are mapped to a single Edge TPU subgraph. At input size 480, 3.27 MiB of the weights are cached in the Edge TPU's SRAM, and only the 21 KiB that do not fit in the SRAM are transferred on every inference (at input size 320, the weights are 3.08 MiB and all of them are cached in the SRAM).

### 6. Running on the CPU {#cpu}

LiteRT uses XNNPACK by default. However, XNNPACK's int8 `BATCH_MATMUL` does not compute the attention correctly, and the mAP on the PC dropped from 29.6 to 17.9 (first 500 images). With `--cpu` and in the evaluation on the PC, the app therefore runs without XNNPACK ([`Detector`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L91)). Running on the CPU is slow without XNNPACK: in the measurement, the detection time on the board was about 230 ms per image (input size 480). This does not affect running on the Edge TPU.

## Quantization-aware training (QAT) {#qat}

[qat.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/qat.py) fine-tunes the model to recover the accuracy lost to quantization. This step is optional and runs on a machine with a GPU. **With the default settings (input size 480, weights per output channel) it had no effect, so the app does not use QAT by default** ([Results](#qat-results)).

- **Fake quantization**: the forward pass applies the same quantization as the TFLite converter (symmetric int8 weights per output channel, 8-bit activations over a min/max range per tensor, sigmoid outputs in steps of 1/256, [`QC`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L91)). As in the Edge TPU model, the attention also quantizes q, k, v, q・k, the softmax (steps of 1/256) and the product of the softmax and v to int8 ([`mix`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L225)). The backward pass propagates the gradients unchanged through the quantization (straight-through estimator). At input size 480, the mAP of the model with fake quantization before training was 38.14, which nearly matches the 38.16 of the real int8 model (same 500 images).
- **Distillation**: the model is trained to reproduce the head outputs (bounding boxes and class scores) of the original float model. No labels are needed, so the training uses the COCO train2017 images (about 117,000 images) without their annotations.
- **Output**: ordinary float weights. As without training, `convert.py` performs the quantization.

### Steps

Copy the scripts in `src/` and the arrays generated by `prepare_data.py` to the training machine. The progress reports during training use only the first 500 evaluation images, so transfer the board's `board480_uint8.npy` (first 500 images) under the name `val480_uint8.npy`. Download the training images with [fetch_coco.py](https://github.com/owhinata/coral-dev/blob/eaebfc0d73daf60e2e650100e589ab5c4654369e/apps/mobilenetv4/src/fetch_coco.py) of the MobileNetV4 app.

```bash
# from the PC to the training machine
scp apps/yolo26/src/{qat,model,coco,yolo26}.py apps/mobilenetv4/src/fetch_coco.py \
    apps/yolo26/requirements-qat.txt <host>:yolo26/
ssh <host> mkdir -p yolo26/data/annotations
scp build/yolo26/data/{calib480_uint8,val480_meta}.npy <host>:yolo26/data/
scp build/yolo26/data/board480_uint8.npy <host>:yolo26/data/val480_uint8.npy
scp build/yolo26/data/annotations/instances_val2017.json <host>:yolo26/data/annotations/

# on the training machine (install PyTorch and torchvision for your GPU first)
cd yolo26
pip install -r requirements-qat.txt
python fetch_coco.py coco                       # COCO train2017, 18 GB
python qat.py --images coco --data data --size 480 --out qat.pt

# back on the PC: convert, compile, deploy
scp <host>:yolo26/qat.pt build/yolo26/qat.pt
cmake -B build/yolo26 -S apps/yolo26 -DQAT_WEIGHTS=$PWD/build/yolo26/qat.pt
cmake --build build/yolo26
cmake --build build/yolo26 --target evaluate
cmake --build build/yolo26 --target deploy
```

With `QAT_WEIGHTS` set, the build also generates `yolo26n_480_qat.tflite`, `yolo26n_480_qat_edgetpu.tflite` and `yolo26n_480_qat.json`, and includes them in the deployment, `evaluate`, `evaluate-board` and ctest (`detect-qat-edgetpu`). The edgetpuvision run targets also use the QAT model.

### Results {#qat-results}

On a Ryzen AI Max+ 395 (Radeon 8060S, ROCm), training the default 3 epochs (5496 steps, batch size 64) at input size 480 took about 2.2 hours (about 41 images per second). For how to install PyTorch, see the note in the [MobileNetV4 guide](mobilenetv4.md#qat).

| Point | mAP50-95 (%) of the model with fake quantization (500 images) |
|---|---|
| Before training | 37.90 |
| 1000 steps | 36.62 |
| 3000 steps | 37.95 |
| 5000 steps (best, saved) | 38.16 |
| 5496 steps (end) | 37.72 |

The following table compares the results at input size 480 with quantization per output channel.

| Training | mAP50-95 (%) on all 4952 images (PC) | mAP50-95 (%) on the first 500 images (PC) | mAP50-95 (%) on the first 500 images (Edge TPU) |
|---|---|---|---|
| No training | 34.05 | 38.16 | 38.46 |
| QAT | 33.76 | 37.44 | 37.26 |

With quantization per output channel, the int8 model is only about 2 points below the float model even without training (40.14 and 38.16 on the first 500 images), which leaves little room for recovery. In addition, the training settings (learning rate, loss weights, activation ranges updated during training) were chosen for quantization per tensor. With quantization per tensor (input size 320), QAT was effective and raised the mAP from 29.41 to 30.33 (Edge TPU, 500 images).

## Edge TPU compiler

As in the [MobileNetV4 app](mobilenetv4.md#edge-tpu), this app uses version 16.0, which Ultralytics redistributes. Mapping the attention to the Edge TPU ([step 1](#split)) and computing the weights per output channel correctly ([step 4](#per-channel)) both became possible with 16.0. Step 3 of "What the conversion does" above was designed for the constraints of 14.1, which was used earlier, but it is still needed with 16.0.

## Results {#results}

Measurement conditions: Coral Dev Board (Debian 13, kernel 7.3, LiteRT 2.4.2, the default `schedutil` CPU frequency governor), input size 480 × 480, COCO val2017.

### Accuracy (mAP50-95)

| Model | mAP50-95 (%) on all 4952 images (PC) | mAP50-95 (%) on the first 500 images (PC) | mAP50-95 (%) on the first 500 images (Edge TPU) |
|---|---|---|---|
| YOLO26n (float, original model) | 36.45 | 40.14 | — |
| YOLO26n (int8) | 34.05 | 38.16 | 38.46 |

- The mAP that Ultralytics publishes for YOLO26n (40.9) is for an input size of 640 × 640.
- The outputs of the restructured float model (segments + attention) match those of the original model (the largest difference is 6e-5). All of the accuracy loss comes from quantization.
- The mAP on the Edge TPU and on the PC (the same int8 model run on the CPU) differed by 0.3 points or less.

### Processing time { #speed }

| Item | Edge TPU (ms) | CPU (ms) |
|---|---|---|
| Inference | 23.4 | 231.1 |
| Post-processing | 1.4 | 1.4 |
| Total | 24.8 | 232.5 |

These are the values per image, measured with `detect.py` processing the same image repeatedly (excluding the first run). "Inference" is the time to set the input tensor, run the model (`invoke()`) and read the output tensors. "Post-processing" is the time to decode the bounding boxes. "Total" is the detection time (inference + post-processing) and does not include pre-processing (letterboxing). The CPU values were measured without XNNPACK ([6. Running on the CPU](#cpu)).

### Input size {#size}

Select the input size with `cmake -DSIZE=<value>`. To build a model of another size, use a separate build directory.

```bash
cmake -B build/yolo26-320 -S apps/yolo26 -DSIZE=320
cmake --build build/yolo26-320
cmake --build build/yolo26-320 --target deploy      # adds yolo26n_320 to ~/work/yolo26/ on the board
```

| Input size | Detection time per image (Edge TPU) | mAP50-95 (%) on all 4952 images (PC) | mAP50-95 (%) on the first 500 images (Edge TPU) | Frame rate on camera video (no display) |
|---|---|---|---|---|
| 320 | 12.1 ms | 27.53 | 31.17 | 30 fps |
| 480 (default) | 24.8 ms | 34.05 | 38.46 | 30 fps |
| 512 | 29.6 ms | 34.76 | 37.87 | 29.4–29.8 fps |

- All values are for int8 models with weights per output channel and without training. At every input size, the whole model is mapped to a single Edge TPU subgraph.
- At input size 512, the detection time was 29.6 ms per image. Together with the rest of the Python processing, this leaves no margin within the camera's frame period (33.3 ms at 30 fps), and frames were dropped occasionally (the frame rate on camera video was 29.4–29.8 fps). The mAP50-95 at input size 480 (all 4952 images, PC) is only 0.7 points below that at 512, and its detection time (24.8 ms) fits within the frame period with margin, so 480 is the default.
- Ultralytics' export is reported to fail to compile at input sizes 416 and 480. With this app's conversion, 480 compiles without problems.
- The earlier default (input size 320, weights per tensor, QAT) had an mAP50-95 of 27.11 on the PC and 30.33 on the Edge TPU.

## Use in edgetpuvision {#edgetpuvision}

With [edgetpuvision](edgetpuvision.md), this app runs object detection with YOLO26n on the camera video and shows the results on HDMI or in a browser. It uses this app's model in place of edgetpuvision's SSD MobileNet V2.

```bash
coral cmake --build build/edgetpuvision --target deploy          # deploy edgetpuvision to the board first
cmake --build build/yolo26 --target run-edgetpuvision            # full screen on HDMI (Ctrl-C to stop)
cmake --build build/yolo26 --target run-edgetpuvision-server     # stream to a browser: http://<board IP>:4664/ (Ctrl-C to stop)
cd build/yolo26 && ctest -R edgetpuvision                        # runs for 10 s without a display and checks that inference took place
```

- edgetpuvision's launcher script runs [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_detect.py) (see [Running apps kept outside edgetpuvision](edgetpuvision.md#external-app)). For every frame, edgetpuvision passes an image downscaled to the model's input size to [`render_gen`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_detect.py#L26). `render_gen` runs detection with `yolo26.py` and draws the results with the same overlay as for SSD. edgetpuvision itself is not modified.
- The targets whose names start with `run-edgetpuvision` run this app's `deploy` first. edgetpuvision is a separate project and is not deployed automatically.
- The model is `yolo26n_480_qat` if the QAT model was built (`-DQAT_WEIGHTS=...`), and `yolo26n_480` otherwise ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/yolo26/CMakeLists.txt#L201-L208)).
- `--threshold` (the confidence threshold) defaults to 0.25. The labels for the model are built into the script, so `--labels` is not needed. To pass other arguments, call the launcher script directly ([example](edgetpuvision.md#external-app)).

| How it was run | Measured values (1280 × 960) |
|---|---|
| No display (`--displaymode none`, the same as `ctest -R edgetpuvision`) | detection 30 fps, CPU about 70 % |
| `run-edgetpuvision-server` | detection 30 fps, streaming 30 fps (4 Mbit/s), CPU about 250 % (of which color conversion and x264 for streaming use about 175 %) |

The detection time is about 25 ms per frame, which fits within the camera's frame period (33.3 ms at 30 fps). HDMI was not connected during the measurement, so display on HDMI (`--displaymode fullscreen`) has not been verified.

### Counting objects {#counter}

Like [Ultralytics' ObjectCounter](https://docs.ultralytics.com/guides/object-counting/), this app counts the objects that cross a line in the camera video. It tracks the detected objects and keeps assigning the same track ID to the same object.

```bash
coral cmake --build build/edgetpuvision --target deploy       # deploy edgetpuvision to the board first
cmake --build build/yolo26 --target run-counter               # full screen on HDMI (Ctrl-C to stop)
cmake --build build/yolo26 --target run-counter-server        # stream to a browser: http://<board IP>:4664/ (Ctrl-C to stop)
cd build/yolo26 && ctest -R counter                           # checks that objects are counted in the test video
```

The overlay shows the counting line (yellow), the bounding boxes and track IDs of the tracked objects, their recent trajectories, and the IN and OUT counts (also per class). To change the line or the classes to count, call the launcher script directly.

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/edgetpuvision_counter.py main_server \
    --model ~/work/yolo26/yolo26n_480 --line 0,0.5,1,0.5 --filter person,car --print'
```

| Option | Meaning |
|---|---|
| `--line X1,Y1,X2,Y2` | The counting line, given as fractions of the width and height of the camera video (default: the vertical line through the center, `0.5,0,0.5,1`; the example above uses the horizontal line through the center) |
| `--filter` | Classes to count (comma-separated, default: all) |
| `--threshold` | Confidence score at which a detection can start a new track (default 0.25) |
| `--print` | Print a line for every count |

- **Tracking** ([tracker.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/tracker.py#L88)): a tracker that uses the same method as ByteTrack, implemented with NumPy only. For each object, a Kalman filter (constant-velocity model) predicts the next position, and the tracker matches detections to the predictions by the overlap of the bounding boxes (IoU). It first matches the detections with a score of 0.25 or more, and then the low-score detections between 0.1 and 0.25. This makes tracking less likely to be interrupted for an object that is partly occluded and scores lower. A new track gets its track ID when it is matched to a detection again in the next frame. A track that has not been matched to a detection for more than 30 frames is deleted.
- **Counting** ([counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/counter.py#L21)): when the movement of an object's center from the previous frame to the current frame crosses the line, the object is counted, only once. Crossing a line that is wider than tall downward, or a line that is taller than wide to the right, is IN; the opposite direction is OUT. This is the same rule as Ultralytics' ObjectCounter (with a line).
- **Test**: the 2-second video that Ultralytics uses to test its Solutions (people walking, 640 × 360) is downloaded at CMake configure time and transferred to the board ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/yolo26/CMakeLists.txt#L50-L57)). The people in this video walk up and down the image, so the test sets the line to the horizontal line through the center (`--line 0,0.5,1,0.5`). It runs the app without a display with the video given to `--source`, and checks that people were counted. In the run, the result was IN 2 and OUT 2.

| How it was run | Measured values (1280 × 960, camera) |
|---|---|
| `run-counter-server` | streaming 30 fps, CPU about 260 % (`run-edgetpuvision-server`, detection only: about 250 %) |

Tracking and counting increased the CPU usage by about 10 points.

### Hiding people {#blur}

Like [Ultralytics' ObjectBlurrer](https://docs.ultralytics.com/guides/object-blurring/), this app hides the people in the camera video with a mosaic and streams the result.

```bash
coral cmake --build build/edgetpuvision --target deploy       # deploy edgetpuvision itself first
cmake --build build/yolo26 --target run-blur-server           # stream to a browser: http://<board IP>:4664/ (Ctrl-C to stop)
cd build/yolo26 && ctest -R blur                              # checks that the people in the test video are hidden
```

Unlike the other apps, this app applies the mosaic to **the pixels of the video before it is encoded**. The edgetpuvision apps stream the video unchanged, and the browser overlays the bounding boxes as SVG. If people were hidden that way, the original video would still reach the browser. This app sends only the video with the mosaic applied, so the video of the hidden people does not leave the board.

For this reason, the app builds its own pipelines instead of using those of edgetpuvision ([object_blurrer.py](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L96)). From edgetpuvision, it uses only the streaming server (`StreamingServer`), unmodified, as a library.

```
camera → (queue that drops old frames) → tee ─┬→ I420 (full size) ───────────────────────→ appsink "full"
                                              └→ GPU downscaling, RGB (model input size) → appsink "small"
downscaled frame: YOLO26n on the Edge TPU → boxes
full-size frame with the same timestamp: mosaic inside the boxes → appsrc → x264 → browser / file
```

- **The same frame**: the mosaic is applied to the very frame in which the objects were detected, so it does not shift relative to people who are moving. Frames are dropped only before the tee, so both branches always receive the same frames.
- **Two threads**: detection on the Edge TPU ([`_on_small`](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L185)) and the mosaic with the hand-off to the encoder ([`_mosaic_loop`](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L221)) run in separate threads. This way, the mosaic of one frame runs in parallel with the detection of the next.
- **Mosaic**: the box is enlarged by 5 % on each side and filled with blocks whose size is 1/10 of its shorter side (at least 8 pixels) ([`pixelate`](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L61)). Frames with nothing to hide are passed to the encoder as they are, without a copy.
- **The confidence threshold defaults to 0.1**: a missed person is a bigger problem than an extra mosaic. In the test video (a scene with many people filmed from above), the app hid 12 people per frame at a threshold of 0.25 and 21 at 0.1. Even so, small people far away and groups of overlapping people are not always detected.

| Option | Meaning |
|---|---|
| `--filter` | Classes to hide (comma-separated, default `person`, `all` for every class) |
| `--threshold` | Confidence threshold for the detections to hide (default 0.1) |
| `--margin` | Fraction by which the box is enlarged (default 0.05) |
| `--block` | Mosaic block size as a fraction of the box's shorter side (default 0.1) |
| `--output` | With `main`, write the result to an mp4 file |

For uses other than `run-blur-server`, call the launcher script directly. `main` neither displays nor streams the video. With `--output`, it writes the result to a file (there is no HDMI display).

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/object_blurrer.py main \
    --model ~/work/yolo26/yolo26n_480 --source ~/work/yolo26/counter_demo.mp4 --output ~/work/yolo26/blur_result.mp4 --print'
```

- **Test** ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/yolo26/CMakeLists.txt#L284)): hides the people in the same video as the object counting test and writes the result to `~/work/yolo26/blur_result.mp4` on the board. It checks that all 62 frames were processed and that people were hidden in at least one frame.

| How it was run (1280 × 960, camera) | Measured values |
|---|---|
| No display (`main`, up to encoding) | input size 480: 29.7–29.8 fps (detection 26.8 ms, mosaic 3.8 ms); input size 320: 30 fps |
| `run-blur-server`, input size 480 | streaming about 28 fps (nothing to hide), about 26 fps (all classes hidden), CPU about 240 % |
| `run-blur-server`, input size 320 (`build/yolo26-320`) | streaming 30 fps (with or without objects to hide), CPU about 200–220 % |

At input size 480, the detection time for one frame (about 27 ms) is close to the camera's frame period (33.3 ms), and streaming did not reach 30 fps. Unlike in the edgetpuvision apps, where detection and video are independent, a frame that detection cannot process in time is also missing from the stream. If you need 30 fps, use input size 320 ([Input size](#size)). In the test video, however, input size 320 hid about 60 % as many people as 480 (12 per frame at a threshold of 0.1).

### Putting cartoon faces over heads {#faces}

This app detects the heads of the people in the video and streams the video with a cartoon face drawn over each head. It uses the [head detector](#head) for detection. The model is not included in the repository, so train and convert it first and place it in `build/yolo26/head/`.

```bash
cmake -B build/yolo26 -S apps/yolo26                          # finds the model in build/yolo26/head/
coral cmake --build build/edgetpuvision --target deploy       # deploy edgetpuvision itself first
cmake --build build/yolo26 --target run-faces-server          # stream to a browser: http://<board IP>:4664/ (Ctrl-C to stop)
cd build/yolo26 && ctest -R faces                             # checks that faces are drawn over the heads in the test video
```

- **Pipelines**: the same pipelines as in [Hiding people](#blur), drawing faces instead of the mosaic ([head_faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/head_faces.py), [`plan` and `paint`](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/object_blurrer.py#L230)). The pixels are rewritten before encoding, so the original video under a face does not leave the board.
- **The same face for the same person**: the app tracks the heads and assigns a face to each person ([`plan`](https://github.com/owhinata/coral-dev/blob/155a3c52f0ca63a263ef91f4599b8807ae113831/apps/yolo26/src/head_faces.py#L96)). Heads are small, and a small movement is enough for the bounding boxes in consecutive frames to stop overlapping, so the tracker uses boxes enlarged to twice their size. If tracking is still interrupted, the face changes.
- **When detection is interrupted**: for 5 frames after the last detection, the app keeps drawing the face at the position predicted by the tracker. No face is drawn on a head that is not detected. Small heads far away are not always detected, so this app is not suitable for uses that require every head to be hidden.
- **Faces**: six kinds (three people, a cat, a bear and a robot), drawn with Pillow at startup ([faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/faces.py)). `python faces.py sheet.png` writes all of them to one image.

| Option | Meaning |
|---|---|
| `--face` | Use your own images (PNG with a transparent background, one or more). The non-transparent part is placed over the head's bounding box |
| `--threshold` | Confidence threshold for a detection to get a new face (default 0.25) |
| `--margin` | Fraction by which the head box is enlarged (default 0.1) |
| `--hold` | Number of frames a face stays after detection is interrupted (default 5) |
| `--output` | With `main`, write the result to an mp4 file |

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/head_faces.py main_server \
    --model ~/work/yolo26/yolo26n-head_480 --face ~/work/yolo26/my_face.png'
```

The measured values with `run-faces-server` (1280 × 960, camera, 0 to 2 heads in view) were: streaming about 28 to 30 fps, detection 24 ms, tracking and drawing the faces 7 to 10 ms, CPU about 280 %.

### Counting workouts {#gym}

Like [Ultralytics' AIGym](https://docs.ultralytics.com/guides/workouts-monitoring/), this app estimates the positions of a person's joints with pose estimation and counts repetitions of exercises such as push-ups.

```bash
coral cmake --build build/edgetpuvision --target deploy       # deploy edgetpuvision itself first
cmake --build build/yolo26 --target run-gym                   # full screen on HDMI (Ctrl-C to stop)
cmake --build build/yolo26 --target run-gym-server            # stream to a browser: http://<board IP>:4664/ (Ctrl-C to stop)
cd build/yolo26 && ctest -R 'gym|pose'                        # counts repetitions in the test video, estimates the joints in the sample image
```

#### The pose model

Pose estimation uses Ultralytics' YOLO26n-pose, a model that detects only people and outputs the positions of 17 joints for each person. The build converts it together with the detection model (`yolo26n-pose_480`).

- **Same conversion**: the layers up to the head are the same as in the detection model, so the methods in "[What the conversion does](#split)" apply unchanged. The head has additional outputs for the joints ([`QSplit.head`](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/model.py#L242)).
- **Joint outputs**: for each stride, the x and y of the joints (offsets from the cell, in units of cells) and the probability that each joint is visible (after a sigmoid) are separate outputs. The original model outputs 17 × (x, y, visibility) interleaved from one convolution. This app splits it into two convolutions so that values with different ranges are not quantized as one tensor ([model.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/model.py#L189)).
- **Edge TPU**: all operations, including the attention, are mapped to a single Edge TPU subgraph. Of the weights, 4.02 MiB are cached on-chip (21 KiB are off-chip).
- **Runtime**: with the pose model, `Detector` also computes `Detector.keypoints` (people × 17 × (x, y, probability of being visible)) along with the bounding boxes of the people ([yolo26.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/yolo26.py#L166)). When `detect.py` is given the pose model, it draws the skeletons.

The following table shows the accuracy (COCO val2017, input size 480, mAP50-95; the joints are evaluated with OKS).

| Model | mAP50-95 (%) of the person boxes (PC, 4952 images) | mAP50-95 (%) of the joints (PC, 4952 images) | mAP50-95 (%) of the person boxes (Edge TPU, 500 images) | mAP50-95 (%) of the joints (Edge TPU, 500 images) |
|---|---|---|---|---|
| YOLO26n-pose (float) | 39.02 | 50.48 | — | — |
| YOLO26n-pose (int8) | 35.76 | 44.98 | 35.38 | 46.03 |

- Quantization lowered the joint accuracy by about 5.5 points. About 1 point of that comes from the rounding of the outputs (steps of 1 to 3 pixels; checked on the first 500 images), and the rest comes from quantization inside the network.
- The accuracy that Ultralytics publishes for YOLO26n-pose is for an input size of 640.
- The detection time was 26.3 ms per image (inference 24.9 ms, post-processing 1.4 ms), about the same as that of the detection model (24.8 ms).

#### How repetitions are counted

Repetitions are counted by the same rule as Ultralytics' AIGym ([gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/gym.py#L24)).

- The app computes the angle at the middle joint of three joints (by default the right shoulder, elbow and wrist).
- When the angle exceeds `--up_angle` (default 145°), the stage becomes "up".
- When the angle falls below `--down_angle` (default 90°) after "up", the app counts one repetition and the stage becomes "down".
- Repetitions are counted per person, so the app assigns track IDs to people with the same tracking as in [Counting objects](#counter). The tracker keeps which detection each track was matched to, so the app can get that person's joints ([edgetpuvision_gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/edgetpuvision_gym.py#L70)).

The overlay shows the skeletons (joints with a visibility probability of 0.5 or more) and the three joints used for the angle (magenta). Next to the middle joint, it shows the track ID, the angle, the count and the stage.

| Option | Meaning |
|---|---|
| `--kpts` | Numbers of the three joints used for the angle (default `6,8,10`: right shoulder, elbow, wrist; `5,7,9` for the left arm, `11,13,15` for a knee, and so on) |
| `--up_angle` / `--down_angle` | Angles used to detect "up" and to count one repetition (default 145 / 90) |
| `--print` | Print a line for every repetition |

- **Test** ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/yolo26/CMakeLists.txt#L278)): the 2-second video that Ultralytics uses to test AIGym (one push-up, filmed from the side, 640 × 360) is downloaded at CMake configure time and deployed. The test checks that the app counts one repetition in this video. Ultralytics' AIGym (PC, PyTorch) also counted one.
- For the joint numbers, choose the arm nearer the camera. With the far-side left arm (`5,7,9`) in this video, the angle was unstable and even Ultralytics' AIGym could not count the repetition.

| How it was run (1280 × 960, camera) | Measured values |
|---|---|
| No display (`--displaymode none`) | CPU about 70 % |
| `run-gym-server` | streaming 30 fps (4 Mbit/s), CPU about 220 % |

## Training a head detector {#head}

This section describes how to train a YOLO26n that detects only people's heads, using the "Human head" class of Open Images V7. Training runs on a machine with a GPU, and the conversion runs on the PC. Models created from the pretrained weights are subject to AGPL-3.0, so this repository contains only the scripts.

- **Data** ([fetch_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/fetch_heads.py)): downloads the images that have at least one ground-truth head box: 49,308 train, 3,711 validation and 11,253 test images. They use about 18 GB of disk space. The annotations are licensed under CC BY 4.0, and the images are listed as CC BY 2.0.
- **Training and QAT** ([train_head.sh](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/train_head.sh)): trains the COCO-pretrained YOLO26n for 60 epochs at input size 480, and then runs 3 epochs of [QAT](#qat). The QAT weights are selected with 500 validation images, and the test split is not used.
- **Evaluation arrays** ([prepare_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/prepare_heads.py)): they have the same format as those of `prepare_data.py`, so `convert.py`, `evaluate.py` and `board_eval.py` can be used unchanged.

```bash
# from the PC to the training machine
scp apps/yolo26/src/{fetch_heads,prepare_heads,qat,model,coco,yolo26}.py apps/yolo26/src/train_head.sh \
    apps/yolo26/requirements-qat.txt <host>:yolo26/

# on the training machine (install PyTorch and torchvision for your GPU first)
cd yolo26
pip install -r requirements-qat.txt
python fetch_heads.py heads                     # about 18 GB
./train_head.sh heads out                       # out/head.pt, out/head_qat.pt
python prepare_heads.py heads data              # test and calibration arrays, about 8 GB

# back on the PC: convert, compile, evaluate (after the steps in "Build")
mkdir -p build/yolo26/head
scp -r <host>:yolo26/out/head.pt <host>:yolo26/out/head_qat.pt <host>:yolo26/data build/yolo26/head/
cd build/yolo26/head
../venv/bin/python ../../../apps/yolo26/src/convert.py --weights head.pt --qat head_qat.pt \
    --calib data/calib480_uint8.npy --out yolo26n-head_480
../../../edgetpu/compiler/usr/bin/edgetpu_compiler -s -o . yolo26n-head_480.tflite
../venv/bin/python ../../../apps/yolo26/src/evaluate.py yolo26n-head_480 --data data

# to the board, together with the model in build/yolo26/head/
cd ../../..
cmake -B build/yolo26 -S apps/yolo26
cmake --build build/yolo26 --target deploy
```

The following table shows the accuracy on the Open Images test split (mAP50-95 / mAP50) and the inference time on the board.

| Model | mAP50-95 / mAP50 (%), float (PC, 11,253 images) | mAP50-95 / mAP50 (%), int8 (PC, 11,253 images) | mAP50-95 / mAP50 (%), Edge TPU (first 500 images) | Edge TPU inference time |
|---|---|---|---|---|
| YOLO26n, 60 epochs | 47.38 / 76.50 | 40.97 / 70.64 | 40.05 / 71.36 | 22.1 ms |
| YOLO26n, 60 epochs + QAT | — | **45.02 / 74.70** | **43.03 / 73.98** | 22.0 ms |

- Unlike the COCO model, this model lost about 6.4 points to quantization, and QAT reduced the loss to about 2.4 points.
- All operations are mapped to the Edge TPU.
- The model has one class (number 0 = head), but `detect.py` and the other apps use the COCO class names, so it is shown as `person`.

## Limitations

- The tested input sizes are 320 × 320, 480 × 480 and 512 × 512.
- The app covers the detection model YOLO26n and the pose estimation model YOLO26n-pose ([Counting workouts](#gym)). Segmentation models and models of size s and larger have not been tested.
- The outputs of the Edge TPU and the CPU differ slightly. The difference in mAP was 0.3 points or less.
- For the COCO model, QAT had no effect with input size 480 and weights per output channel ([Results](#qat-results)). It was effective for the [head detector](#head).
- An experiment that replaced the backbone with MobileNetV4 Conv-S did not reach the results of this YOLO26n and was discontinued ([record](../technical/yolo26_mnv4.md)).
