# YOLO26n

An app for running YOLO26n, the smallest model of [Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/), on the Edge TPU. It converts the pretrained model into one int8 TFLite model on the PC, compiles it for the Edge TPU and deploys it to the board.

YOLO26n has two attention blocks. Edge TPU Compiler 16.0 maps the attention's operations (matrix products and softmax) to the Edge TPU as well, so the whole model, attention included, runs on the Edge TPU. At the default 480×480 input, one image takes about 25 ms including the post-processing in Python, within the camera's 30 fps ([Results](#results)).

!!! warning "License"
    The Ultralytics code and pretrained weights are AGPL-3.0. The same license applies to models converted from them, so this repository contains no converted models. They are only created in the build directory.

## Layout

| File | Content |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/CMakeLists.txt) | Environment, data, conversion, compilation, deployment, ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/requirements.txt) | Conversion environment on the PC (PyTorch, Ultralytics, TensorFlow) |
| [src/model.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py) | The model rebuilt (conv-only segments + attention) and the simulated quantization |
| [src/onnx_tf.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/onnx_tf.py) | ONNX → TensorFlow translation (for conv-only graphs) |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py) | Pretrained model → one int8 TFLite model (attention included) |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/prepare_data.py) | COCO → calibration and evaluation arrays |
| [src/yolo26.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py) | Runtime (model + post-processing), used on the board and the PC |
| [src/detect.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/detect.py) | Detect objects in one image on the board |
| [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_detect.py) | App for detecting in the camera image with [edgetpuvision](edgetpuvision.md) |
| [src/edgetpuvision_counter.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_counter.py) / [tracker.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/tracker.py) / [counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/counter.py) | App that counts objects crossing a line ([Counting objects](#counter)) |
| [src/object_blurrer.py](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py) | App that streams the video with people hidden by a mosaic ([Hiding people](#blur)) |
| [src/head_faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/head_faces.py) / [faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/faces.py) | App that streams the video with cartoon faces over the heads ([Putting cartoon faces over heads](#faces)) |
| [src/edgetpuvision_gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/edgetpuvision_gym.py) / [gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/gym.py) | App that counts workout repetitions from the pose ([Counting workouts](#gym)) |
| [src/board_eval.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/board_eval.py) | Run the detector over the evaluation images on the board |
| [src/evaluate.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/evaluate.py) / [coco.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/coco.py) | mAP measurement (PC) |
| [src/qat.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/qat.py) | Quantization-aware training (optional, on a machine with a GPU) |
| [src/fetch_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/fetch_heads.py) / [prepare_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/prepare_heads.py) / [train_head.sh](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/train_head.sh) | Data and training of a head detector ([Training a head detector](#head), optional) |
| [requirements-qat.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/requirements-qat.txt) | Training environment for QAT |

## Prerequisites

- CMake 3.16 or later, Python 3.12, git, curl, unzip
- Internet access. The first build downloads PyTorch / TensorFlow (several GB), part of COCO 2017 (1.5 GB), its annotations (250 MB) and the YOLO26n weights
- `~/.litert` (`ai-edge-litert` + PyCoral) on the board (see [LiteRT + PyCoral](../technical/litert_pycoral.md))

The conversion needs no GPU and takes a few minutes on the PC's CPU (only the optional [QAT](#qat) needs a GPU).

## Build

```bash
cmake -B build/yolo26 -S apps/yolo26
cmake --build build/yolo26                    # environment, data, conversion, compilation
cmake --build build/yolo26 --target evaluate  # mAP on the PC (4952 images, a few minutes)
```

This creates the following files in `build/yolo26/`.

- `yolo26n_480.tflite` — int8 model (for the CPU)
- `yolo26n_480_edgetpu.tflite` — for the Edge TPU
- `yolo26n_480.json` — the output tensors
- `yolo26n-pose_480.tflite`, `yolo26n-pose_480_edgetpu.tflite`, `yolo26n-pose_480.json` — the pose model YOLO26n-pose ([Counting workouts](#gym))

The input size can be changed with `cmake -DSIZE=<value>` (a multiple of 32). The default is 480; 320 and 512 have been verified as well ([Input size](#size)).

## Deploy and run

```bash
cmake --build build/yolo26 --target deploy    # models and scripts to the board
cmake --build build/yolo26 --target run       # detect objects in a sample image on the Edge TPU
cd build/yolo26 && ctest -V                   # detect on the Edge TPU and on the CPU
```

Example output of `run`. The first inference is slower because the weights are written to the Edge TPU. The values in parentheses are the parts (inference, post-processing).

```
36.2 ms  (inference 34.3, decode 1.8)
24.8 ms  (inference 23.3, decode 1.5)
24.8 ms  (inference 23.4, decode 1.4)
24.8 ms  (inference 23.4, decode 1.4)
24.8 ms  (inference 23.4, decode 1.4)
person: 0.97 [1, 16, 512, 598]
tie: 0.31 [218, 409, 300, 533]
```

The image with the boxes drawn is saved as `~/work/yolo26/result.jpg` on the board. To try another image, run the following on the board. `--cpu` runs the int8 model on the CPU ([Running on the CPU](#cpu)).

```bash
cd ~/work/yolo26
~/.litert/bin/python detect.py --model yolo26n_480 --input <image> --output result.jpg
```

In your own program, use [`Detector`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L74).

```python
from PIL import Image
from yolo26 import Detector, letterbox

det = Detector('yolo26n_480')                    # Edge TPU; edgetpu=False for the CPU
image, scale, pad_x, pad_y = letterbox(Image.open('input.jpg'), det.size)
for x1, y1, x2, y2, score, cls in det.detect(image, conf=0.25):
    ...                                          # coordinates are pixels of the model input (480×480)
```

### Accuracy on the board

Copy the evaluation images (500 images, about 150 MB) to the board; the PC then scores the detections the board prints. The board needs no `pycocotools`.

```bash
cmake --build build/yolo26 --target deploy-eval
cmake --build build/yolo26 --target evaluate-board
```

## What the conversion does

### 1. Cut into segments around the attention {#split}

YOLO26n applies self-attention twice (layers 10 and 22) to the stride-32 feature map (15×15 at 480 input). This app cuts the model into three segments before and after the attention. The segments are translated to TensorFlow as conv-only graphs (steps 2 and 3), the attention is written in TensorFlow directly, and everything is joined into one model ([`QSplit`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L152), [convert.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py#L91)).

```
Segment A : image → f4, f6, a10, b10, q10, k10, v10, pev10
Attention : s10 = v10 × softmax(q10・k10) + pev10
Segment B : f4, f6, a10, b10, s10 → box8, cls8, box16, cls16, cc22, bn22, q22, k22, v22, pev22
Attention : s22 = v22 × softmax(q22・k22) + pev22
Segment C : cc22, bn22, s22 → box32, cls32
```

- `q`, `k` and `v` are the query, key and value of every position, `pev` the positional term. The attention covers 225 positions (at 480 input) and 2 heads.
- The attention is written with `RESHAPE`, `TRANSPOSE`, `BATCH_MATMUL` and `SOFTMAX` only ([`attention`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py#L47)). Compiler 16.0 maps all of them to the Edge TPU.
- The original model computes `q`, `k` and `v` with one convolution and slices its output. This app computes each of them with a convolution of its own instead (the idea of step 2, [`tpu_parts`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L280)). The attention's scale 1/√d is folded into the weights of the `q` convolution.
- `box*` / `cls*` are the head outputs for the strides 8, 16 and 32 (distances to the four box edges, and the probabilities of the 80 classes).
- Removing the attention without retraining drops the float mAP from 29.6 to 18.6, so the attention has to stay.

!!! note "The earlier design (compiler 14.1)"
    Compiler 14.1 cannot map the attention to the Edge TPU; compiling the whole model stopped it with an internal error. Earlier, therefore, the three segments were separate Edge TPU models, and LiteRT computed the attention on the board's CPU. That took about 17 ms per image (14.5 ms for the three segments, 1.3 ms for the attention, 1.5 ms for post-processing); one model takes about 12 ms. At 512 input, the attention alone took 6.5 ms on the CPU.

### 2. Replace tensor slices by convolutions

The original model often splits a convolution's output in two along the channels (`chunk` / `split`). In TFLite that becomes `STRIDED_SLICE` or `SPLIT`, which gets in the way of mapping to the Edge TPU. This app splits the convolution before the slice into two: one that produces only the first half of the channels and one that produces the second half ([`part`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L115)). The result is the same.

### 3. Translate ONNX to TensorFlow with our own code

[onnx2tf](https://github.com/PINTO0309/onnx2tf) puts `TRANSPOSE` around concatenations, and the Edge TPU compiler (14.1 and 16.0 alike) leaves everything after the first one to the CPU. The segments use only nine kinds of operations, so a small translator builds every tensor as NHWC from the start ([onnx_tf.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/onnx_tf.py)). The segments contain no `TRANSPOSE`. The attention is written in TensorFlow without going through ONNX, so the translator handles the conv segments only.

Ultralytics' export (`yolo export format=edgetpu`, which uses onnx2tf) also maps the attention to the Edge TPU at 320 and 512 input. Its model, however, has 350 convolutions (this app: 107) as well as `STRIDED_SLICE` and others, and its inference on the board took 27.3 ms at 320 and 64.7 ms at 512 (this app: 10.5 ms and 27.7 ms).

Upsampling uses `tf.compat.v1.image.resize_nearest_neighbor`: the `RESIZE_NEAREST_NEIGHBOR` that `tf.image.resize` produces has a newer operation version, which compiler 14.1 rejected.

### 4. Quantize the weights per output channel {#per-channel}

As the TFLite converter does by default, convolution weights are quantized with a separate scale per output channel ([convert.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py#L106-L111)).

Within one convolution, the size of the weights after folding in BatchNorm differs widely between output channels (in YOLO26n the largest channel is 6 times the smallest in the median convolution, and up to 142 times). With one scale per weight tensor, channels with small weights use only a few of the 255 steps: 12 % of the 10,340 channels get fewer than 16 of 127 steps, and in the depthwise convolutions of the head that gives the classes, half of the channels get 3 or 4. With a scale per output channel, every channel uses all the steps.

| Weight scales (board, 500 images, mAP50-95) | 320 | 512 |
|---|---|---|
| per tensor | 29.41 | 35.79 |
| per output channel (this app) | 31.17 | 37.87 |

!!! note "With compiler 14.1"
    Compiler 14.1, used earlier, compiles models with a scale per output channel, but on the Edge TPU their results differed widely from the CPU (by up to 187 steps in the class outputs) and objects that are not there were detected (26.65 with the earlier three-segment design; 30.94 on the CPU). While on 14.1 the weights were therefore quantized per tensor, and [QAT](#qat) recovered part of the lost accuracy. With 16.0 the Edge TPU results nearly match the CPU.

### 5. Post-processing

The YOLO26 head is trained to give exactly one box per object. No NMS is needed; the boxes are simply taken in order of probability ([`Detector.detect`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L130)). The class probabilities are compared with the threshold as uint8, and only the positions that pass are converted to float.

The Edge TPU compiler reorders a model's outputs and drops their names. `convert.py` therefore records the shape, scale and zero point of every output in the JSON file, and the runtime finds the outputs by those three values ([`Detector.find`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L102)).

The quantized operations are `CONV_2D`, `DEPTHWISE_CONV_2D`, `LOGISTIC`, `MUL`, `ADD`, `CONCATENATION`, `MAX_POOL_2D`, `RESIZE_NEAREST_NEIGHBOR`, `PAD` and `QUANTIZE` (the segments) and `RESHAPE`, `TRANSPOSE`, `BATCH_MATMUL` and `SOFTMAX` (the attention); all 392 are mapped to one Edge TPU subgraph. At 480 input, 3.27 MiB of weights are cached in the Edge TPU's SRAM and only the 21 KiB that do not fit are streamed with every inference (at 320, the 3.08 MiB all fit).

### 6. Running on the CPU {#cpu}

LiteRT uses XNNPACK by default, but XNNPACK's int8 `BATCH_MATMUL` gets the attention wrong: the mAP on the PC dropped from 29.6 to 17.9 (first 500 images). `--cpu` and the evaluation on the PC therefore run without XNNPACK ([`Detector`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L91)), which makes the CPU slower: about 230 ms per image on the board (480 input). This does not concern the Edge TPU.

## Quantization-aware training (QAT) {#qat}

[qat.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/qat.py) fine-tunes the model to recover accuracy lost in quantization. It is optional and runs on a machine with a GPU. **With the default settings (480 input, weights per output channel) it did not help, so the app does not use it by default** ([Results](#qat-results)).

- **Simulated quantization**: the forward pass applies the same quantization as the TFLite converter (symmetric int8 weights per output channel, 8 bits over a min/max range per activation tensor, 1/256 steps after a sigmoid) ([`QC`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L91)). The attention is quantized as in the Edge TPU model too: q, k, v, q・k, the softmax (1/256 steps) and its product with v are int8 ([`mix`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L225)). The backward pass passes straight through it. At 480 input, the simulated int8 mAP before training is 38.14, matching the 38.16 of the real int8 model (same 500 images).
- **Distillation**: the model learns to reproduce the head outputs (boxes and class scores) of the original float model. No labels are needed, so COCO train2017 (about 117,000 images) is used without its annotations.
- **Output**: ordinary float weights. The quantization itself is done by `convert.py`, as without training.

### Steps

Put the scripts from `src/` and the arrays made by `prepare_data.py` on the training machine. Only the first 500 evaluation images are used, for the progress reports during training, so send the board's `board480_uint8.npy` (first 500 images) as `val480_uint8.npy`. The training images are downloaded with [fetch_coco.py](https://github.com/owhinata/coral-dev/blob/eaebfc0d73daf60e2e650100e589ab5c4654369e/apps/mobilenetv4/src/fetch_coco.py) of the MobileNetV4 app.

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

With `QAT_WEIGHTS` set, `yolo26n_480_qat.tflite`, `yolo26n_480_qat_edgetpu.tflite` and `yolo26n_480_qat.json` are built as well and become part of the deployment, `evaluate`, `evaluate-board` and ctest (`detect-qat-edgetpu`). The edgetpuvision targets use the QAT model as well.

### Results {#qat-results}

On a Ryzen AI Max+ 395 (Radeon 8060S, ROCm), the default 3 epochs (5496 steps, batch 64) at 480 input took about 2.2 hours (about 41 images per second). For installing PyTorch there, see the note in the [MobileNetV4 guide](mobilenetv4.md#qat).

| Point | mAP50-95 with simulated quantization (500 images) |
|---|---|
| Before training | 37.90 |
| 1000 steps | 36.62 |
| 3000 steps | 37.95 |
| 5000 steps (best, saved) | 38.16 |
| 5496 steps (end) | 37.72 |

| 480 input, per output channel | All 4952 images (PC) | First 500 images (PC) | First 500 images (Edge TPU) |
|---|---|---|---|
| No training | 34.05 | 38.16 | 38.46 |
| QAT | 33.76 | 37.44 | 37.26 |

With weights per output channel, the int8 model is only about 2 points below float even without training (40.14 and 38.16 on the first 500 images), which leaves little to recover; and the training settings (learning rate, loss weights, activation ranges updated during training) were chosen for weights per tensor. With weights per tensor (320 input), QAT did help: 29.41 → 30.33 (Edge TPU, 500 images).

## Edge TPU compiler

As in the [MobileNetV4 app](mobilenetv4.md#edge-tpu), the 16.0 that Ultralytics redistributes is used. Mapping the attention to the Edge TPU ([step 1](#split)) and computing weights per output channel correctly ([step 4](#per-channel)) both need 16.0. Step 3 of the conversion above was made for the limits of 14.1, used earlier, but is still needed with 16.0.

## Results {#results}

Measured on the Coral Dev Board (Debian 13, kernel 7.3, LiteRT 2.4.2, the default `schedutil` CPU governor) at 480×480 input on COCO val2017.

### Accuracy (mAP50-95)

| Model | All 4952 images (PC) | First 500 images (PC) | First 500 images (Edge TPU) |
|---|---|---|---|
| YOLO26n (float, original model) | 36.45 | 40.14 | — |
| YOLO26n (int8) | 34.05 | 38.16 | 38.46 |

- The mAP Ultralytics publishes for YOLO26n (40.9) is for 640×640 input.
- The rebuilt float model (segments + attention) gives the same outputs as the original model (largest difference 6e-5). All of the accuracy loss comes from quantization.
- The mAP on the Edge TPU and on the PC (the same int8 model on the CPU) agree within 0.3 points.

### Speed

| Item | Edge TPU (ms) | CPU (ms) |
|---|---|---|
| Inference | 23.4 | 231.1 |
| Post-processing | 1.4 | 1.4 |
| Total | 24.8 | 232.5 |

Measured with `detect.py` on the same image processed repeatedly (not the first run). The CPU values are without XNNPACK ([6. Running on the CPU](#cpu)).

### Input size {#size}

The input size is chosen with `cmake -DSIZE=<value>`. Build other sizes in a separate build directory.

```bash
cmake -B build/yolo26-320 -S apps/yolo26 -DSIZE=320
cmake --build build/yolo26-320
cmake --build build/yolo26-320 --target deploy      # adds yolo26n_320 to ~/work/yolo26/ on the board
```

| Input | One image (Edge TPU) | All 4952 images (PC) | First 500 images (Edge TPU) | Camera (no display) |
|---|---|---|---|---|
| 320 | 12.1 ms | 27.53 | 31.17 | 30 fps |
| 480 (default) | 24.8 ms | 34.05 | 38.46 | 30 fps |
| 512 | 29.6 ms | 34.76 | 37.87 | 29.4–29.8 fps |

- All are int8 with weights per output channel, without training, and the whole model is mapped to one Edge TPU subgraph.
- At 512, one image takes 29.6 ms; with the rest of the Python work there is no margin left in a camera frame (33.3 ms), and frames are dropped now and then. 480 is only 0.7 points below 512 and keeps up with 30 fps with time to spare, so it is the default.
- Ultralytics' export is said to fail to compile at 416 and 480; with this app's conversion 480 compiles without problems.
- The earlier default, 320 with weights per tensor and QAT, reached 27.11 on the PC and 30.33 on the Edge TPU.

## Use in edgetpuvision {#edgetpuvision}

With [edgetpuvision](edgetpuvision.md), the camera image is run through YOLO26n and shown on HDMI or in a browser, with this app's models in place of edgetpuvision's SSD MobileNet V2.

```bash
cmake --build build/edgetpuvision --target deploy                # first edgetpuvision itself
cmake --build build/yolo26 --target run-edgetpuvision            # full screen on HDMI (Ctrl-C to stop)
cmake --build build/yolo26 --target run-edgetpuvision-server     # stream to a browser: http://<board IP>:4664/ (Ctrl-C to stop)
cd build/yolo26 && ctest -R edgetpuvision                        # 10 s without a display, checks that inference took place
```

- edgetpuvision's launcher runs [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_detect.py) (see [Running apps kept outside edgetpuvision](edgetpuvision.md#external-app)). For every frame, edgetpuvision hands an image scaled to the model's input size to [`render_gen`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_detect.py#L26), which detects with `yolo26.py` and draws with the same overlay as for SSD. edgetpuvision itself is unchanged.
- The `run-edgetpuvision` targets deploy this app first. edgetpuvision is another project and is not deployed automatically.
- The model is `yolo26n_480_qat` if the QAT model was built (`-DQAT_WEIGHTS=...`), `yolo26n_480` otherwise ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/CMakeLists.txt#L174-L191)).
- `--threshold` defaults to 0.25. The labels are built in, so `--labels` is not needed. For other arguments, call the launcher directly ([example](edgetpuvision.md#external-app)).

| How | Measured (1280x960) |
|---|---|
| No display (`--displaymode none`, as in `ctest -R edgetpuvision`) | inference 30 fps, CPU about 70 % |
| `run-edgetpuvision-server` | inference 30 fps, stream 30 fps (4 Mbit/s), CPU about 250 % (of which color conversion and x264 for the stream about 175 %) |

One frame takes about 25 ms, within the camera's 30 fps. Showing on HDMI (`--displaymode fullscreen`) has not been verified: HDMI was disconnected at the time.

### Counting objects {#counter}

Like [Ultralytics' ObjectCounter](https://docs.ultralytics.com/guides/object-counting/), this counts objects that cross a line in the camera image. Detected objects are tracked, so each keeps its number from frame to frame.

```bash
cmake --build build/edgetpuvision --target deploy             # first edgetpuvision itself
cmake --build build/yolo26 --target run-counter               # full screen on HDMI (Ctrl-C to stop)
cmake --build build/yolo26 --target run-counter-server        # stream to a browser: http://<board IP>:4664/ (Ctrl-C to stop)
cd build/yolo26 && ctest -R counter                           # checks counting on the test video
```

The overlay shows the counting line (yellow), the tracked objects with their numbers and recent paths, and the IN and OUT counts (also per class). To change the line or the classes, call the launcher directly:

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/edgetpuvision_counter.py main_server \
    --model ~/work/yolo26/yolo26n_480 --line 0,0.5,1,0.5 --filter person,car --print'
```

| Option | Meaning |
|---|---|
| `--line X1,Y1,X2,Y2` | The counting line, in fractions of the camera image's width and height (default: a vertical line down the middle, `0.5,0,0.5,1`; the example above uses the horizontal one across the middle) |
| `--filter` | Classes to count (comma-separated, default: all) |
| `--threshold` | Detection score that can start a track (default 0.25) |
| `--print` | Print a line for every count |

- **Tracking** ([tracker.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/tracker.py#L88)): tracking in the manner of ByteTrack, written with NumPy only. Each object has a constant-velocity Kalman filter that predicts its next position, and detections are matched to the predictions by box overlap (IoU): first those scoring 0.25 or more, then the weak ones between 0.1 and 0.25, so an object that is partly hidden and scores lower keeps its track. A new track gets its number once it is matched again in the next frame. Tracks lost for 30 frames are dropped.
- **Counting** ([counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/counter.py#L21)): when the step of an object's centre from the previous frame to this one crosses the line, the object is counted, once. Down across a line wider than tall, or right across a taller one, is IN; the other way is OUT. This is the rule of Ultralytics' ObjectCounter with a line.
- **Test**: the 2-second video that Ultralytics uses to test its Solutions (people walking, 640x360) is downloaded at configure time and deployed ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/CMakeLists.txt#L47-L54)). The people in it walk up and down, so the test uses the horizontal line across the middle (`--line 0,0.5,1,0.5`), runs the counter on the video with `--source` and no display, and checks that people were counted (IN 2, OUT 2).

| How | Measured (1280x960, camera) |
|---|---|
| `run-counter-server` | stream 30 fps, CPU about 260 % (`run-edgetpuvision-server`, detection only: about 250 %) |

Tracking and counting add about 10 points of CPU.

### Hiding people {#blur}

Like [Ultralytics' ObjectBlurrer](https://docs.ultralytics.com/guides/object-blurring/), this hides the people in the camera image with a mosaic and streams the result.

```bash
cmake --build build/edgetpuvision --target deploy             # first edgetpuvision itself
cmake --build build/yolo26 --target run-blur-server           # stream to a browser: http://<board IP>:4664/ (Ctrl-C to stop)
cd build/yolo26 && ctest -R blur                              # checks that the people in the test video are hidden
```

Unlike the other apps, the mosaic goes into **the pixels of the video before it is encoded**. The edgetpuvision apps stream the video unchanged and let the browser draw the boxes over it as SVG; hiding people that way would still send the original video to the browser. This app sends only the hidden video, so the hidden people never leave the board.

The pipelines are therefore this app's own, not edgetpuvision's ([object_blurrer.py](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L96)). Of edgetpuvision, only the streaming server (`StreamingServer`) is used, as a library and unchanged.

```
camera → (queue that drops old frames) → tee ─┬→ I420 (full size) ─────────────────────→ appsink "full"
                                              └→ GPU scaling, RGB (model input size) → appsink "small"
scaled frame: YOLO26n on the Edge TPU → boxes
full-size frame with the same timestamp: mosaic inside the boxes → appsrc → x264 → browser / file
```

- **The same frame**: the mosaic goes into the very frame the boxes were found in, so it does not lag behind people who move. Frames are dropped before the tee only, so both branches always get the same frames.
- **Two threads**: detection on the Edge TPU ([`_on_small`](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L185)) and the mosaic with the hand-off to the encoder ([`_mosaic_loop`](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L221)) run in separate threads, so the mosaic of one frame overlaps with the detection of the next.
- **Mosaic**: the box is enlarged by 5 % on each side and filled with cells of 1/10 of its shorter side (at least 8 pixels) ([`pixelate`](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L61)). Frames with nothing to hide go to the encoder as they are, without a copy.
- **Threshold 0.1 by default**: missing a person matters more than an extra mosaic. In the test video (many people seen from above) it hid 12 people per frame at 0.25 and 21 at 0.1. Small people far away and groups of overlapping people are still missed.

| Option | Meaning |
|---|---|
| `--filter` | Classes to hide (comma-separated, default `person`, `all` for every class) |
| `--threshold` | Detection score to hide (default 0.1) |
| `--margin` | Fraction by which the box is enlarged (default 0.05) |
| `--block` | Mosaic cell size as a fraction of the box's shorter side (default 0.1) |
| `--output` | With `main`, write the result to an mp4 file |

For other uses, call the launcher directly. `main` neither shows nor streams; `--output` writes the result to a file (there is no HDMI display).

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/object_blurrer.py main \
    --model ~/work/yolo26/yolo26n_480 --source ~/work/yolo26/counter_demo.mp4 --output ~/work/yolo26/blur_result.mp4 --print'
```

- **Test** ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/CMakeLists.txt#L266)): hides the people in the counter test's video and writes `~/work/yolo26/blur_result.mp4` on the board. It checks that people were hidden in all 62 frames.

| How (1280x960, camera) | Measured |
|---|---|
| No display (`main`, up to the encoder) | 480 input: 29.7–29.8 fps (detection 26.8 ms, mosaic 3.8 ms); 320 input: 30 fps |
| `run-blur-server`, 480 input | stream about 28 fps (nothing to hide), about 26 fps (all classes hidden), CPU about 240 % |
| `run-blur-server`, 320 input (`build/yolo26-320`) | stream 30 fps (with or without objects to hide), CPU about 200–220 % |

At 480 input, detecting one frame (about 27 ms) comes close to a camera frame (33.3 ms), and the stream does not reach 30 fps: unlike the edgetpuvision apps, where detection and video are separate, a frame whose detection is late is also missing from the stream. Use 320 input for 30 fps ([Input size](#size)); in the test video, though, 320 hid about 60 % of the people 480 hid (12 per frame at threshold 0.1).

### Putting cartoon faces over heads {#faces}

Finds the heads of the people in the video and streams it with a cartoon face over each one. It uses the [head detector](#head). The model is not part of the repository, so train and convert it first and leave it in `build/yolo26/head/`.

```bash
cmake -B build/yolo26 -S apps/yolo26                          # finds the model in build/yolo26/head/
cmake --build build/edgetpuvision --target deploy             # edgetpuvision itself first
cmake --build build/yolo26 --target run-faces-server          # stream to a browser: http://<board IP>:4664/ (Ctrl-C to stop)
cd build/yolo26 && ctest -R faces                             # puts faces over the heads in a test video
```

- **Pipelines**: those of [hiding people](#blur), with faces painted instead of the mosaic ([head_faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/head_faces.py), [`plan` and `paint`](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/object_blurrer.py#L230)). The pixels are changed before encoding, so what is under a face never leaves the board.
- **The same face for the same person**: the heads are tracked and each person is given a face ([`plan`](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/head_faces.py#L56)). Heads are small and a little movement is enough for the boxes of two frames not to overlap, so the tracker works on boxes enlarged to twice the size. When a track still breaks, the face changes.
- **Missed heads**: for 5 frames after its last detection a head keeps its face, at the predicted position. A head that is not detected gets no face. Small heads far away are missed, so do not rely on this app where everybody must be hidden.
- **Faces**: three people, a cat, a bear and a robot, drawn with Pillow at start ([faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/faces.py)). `python faces.py sheet.png` writes them all to one image.

| Option | Meaning |
|---|---|
| `--face` | Use pictures of your own (PNG with a transparent background, one or more). The part that is not transparent covers the head box |
| `--threshold` | Score of a detection that gets a new face (default 0.25) |
| `--margin` | Fraction by which the head box is enlarged (default 0.1) |
| `--hold` | Frames a face stays after the head was last detected (default 5) |
| `--output` | With `main`, write the result to an mp4 file |

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/head_faces.py main_server \
    --model ~/work/yolo26/yolo26n-head_480 --face ~/work/yolo26/my_face.png'
```

Measured with `run-faces-server` (1280x960, camera, 0 to 2 heads in view): about 28 to 30 fps streamed, detection 24 ms, drawing the faces 7 to 10 ms, CPU about 280 %.

### Counting workouts {#gym}

Like [Ultralytics' AIGym](https://docs.ultralytics.com/guides/workouts-monitoring/), this estimates the positions of a person's joints and counts repetitions of push-ups and the like.

```bash
cmake --build build/edgetpuvision --target deploy             # first edgetpuvision itself
cmake --build build/yolo26 --target run-gym                   # full screen on HDMI (Ctrl-C to stop)
cmake --build build/yolo26 --target run-gym-server            # stream to a browser: http://<board IP>:4664/ (Ctrl-C to stop)
cd build/yolo26 && ctest -R 'gym|pose'                        # counts in the test video, finds the joints in the sample image
```

#### The pose model

The pose comes from Ultralytics' YOLO26n-pose, which finds people only and gives the positions of 17 joints for each. The build converts it along with the detection model (`yolo26n-pose_480`).

- **Same conversion**: the layers up to the head are those of the detection model, so the steps of "[What the conversion does](#split)" apply as they are. The head adds the joints ([`QSplit.head`](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/model.py#L242)).
- **Joint outputs**: for every stride, the x and y of the joints (offsets from the cell, in cells) and the probability that each is visible (after a sigmoid) are separate outputs. The original model gives 17 × (x, y, visibility) interleaved from one convolution; it is split into two convolutions so that values of different ranges are not quantized as one tensor ([model.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/model.py#L189)).
- **Edge TPU**: all operations, the attention included, are mapped to one Edge TPU subgraph, and the 4.02 MiB of weights fit on the chip (21 KiB off-chip).
- **Runtime**: with the pose model, `Detector` also gives `Detector.keypoints` (people × 17 × (x, y, probability of being visible)) along with the boxes ([yolo26.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/yolo26.py#L166)). `detect.py` draws the skeleton.

Accuracy (COCO val2017, 480 input, mAP50-95; joints by OKS):

| Model | Person box (PC, 4952 images) | Joints (PC, 4952 images) | Person box (Edge TPU, 500 images) | Joints (Edge TPU, 500 images) |
|---|---|---|---|---|
| YOLO26n-pose (float) | 39.02 | 50.48 | — | — |
| YOLO26n-pose (int8) | 35.76 | 44.98 | 35.38 | 46.03 |

- Quantization costs the joints about 5.5 points. Rounding the outputs (steps of 1 to 3 pixels) accounts for about 1 point (checked on the first 500 images); the rest comes from quantization inside the network.
- The accuracy Ultralytics publishes for YOLO26n-pose is for 640 input.
- One image takes 26.3 ms (inference 24.9 ms, post-processing 1.4 ms), about the same as the detection model (24.8 ms).

#### How repetitions are counted

By the rule of Ultralytics' AIGym ([gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/gym.py#L24)):

- The angle at the middle of three joints (by default the right shoulder, elbow and wrist) is measured.
- Above `--up_angle` (default 145°) the stage becomes "up".
- Going below `--down_angle` (default 90°) after "up" counts one repetition and makes the stage "down".
- Repetitions are counted per person, so people are numbered with the same tracking as in [Counting objects](#counter). The tracker remembers which detection each track matched, which gives the person's joints ([edgetpuvision_gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/edgetpuvision_gym.py#L70)).

The overlay shows the skeletons (joints at least 0.5 likely to be visible), the three joints the angle is measured at (magenta), and next to the middle one the person's number, the angle, the count and the stage.

| Option | Meaning |
|---|---|
| `--kpts` | The three joints for the angle (default `6,8,10`: right shoulder, elbow, wrist; `5,7,9` for the left arm, `11,13,15` for a knee, and so on) |
| `--up_angle` / `--down_angle` | Angles for "up" and for one repetition (default 145 / 90) |
| `--print` | Print a line for every repetition |

- **Test** ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/CMakeLists.txt#L310)): the 2-second video that Ultralytics uses to test AIGym (one push-up, filmed from the side, 640x360) is downloaded at configure time and deployed. The test checks that it counts one repetition; Ultralytics' AIGym (PC, PyTorch) also counts one.
- Choose the arm nearer the camera. With the far, left arm (`5,7,9`) in this video, the angle is unsteady and even Ultralytics' AIGym counts nothing.

| How (1280x960, camera) | Measured |
|---|---|
| No display (`--displaymode none`) | CPU about 70 % |
| `run-gym-server` | stream 30 fps (4 Mbit/s), CPU about 220 % |

## Training a head detector {#head}

How to train a YOLO26n that finds only people's heads, on the "Human head" class of Open Images V7. The training runs on a machine with a GPU, the conversion on the PC. Models built from the pretrained weights are AGPL-3.0, so this repository contains only the scripts.

- **Data** ([fetch_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/fetch_heads.py)): downloads every image with at least one head box: 49,308 train, 3,711 validation and 11,253 test images, about 18 GB on disk. The annotations are CC BY 4.0, the images are listed as CC BY 2.0.
- **Training and QAT** ([train_head.sh](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/train_head.sh)): trains the COCO-pretrained YOLO26n for 60 epochs at input 480, followed by 3 epochs of [QAT](#qat). The QAT checkpoint is picked on 500 validation images; the test split is not used.
- **Evaluation arrays** ([prepare_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/prepare_heads.py)): the same format as `prepare_data.py`, so `convert.py`, `evaluate.py` and `board_eval.py` work unchanged.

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

Accuracy on the Open Images test split (mAP50-95 / mAP50) and inference time on the board:

| Model | float (PC, 11,253 images) | int8 (PC, 11,253 images) | Edge TPU (first 500 images) | Inference |
|---|---|---|---|---|
| YOLO26n, 60 epochs | 47.38 / 76.50 | 40.97 / 70.64 | 40.05 / 71.36 | 22.1 ms |
| YOLO26n, 60 epochs + QAT | — | **45.02 / 74.70** | **43.03 / 73.98** | 22.0 ms |

- Unlike the COCO model, this one loses a lot to quantization, about 6.4 points; QAT reduces that to about 2.4.
- All operations run on the Edge TPU.
- There is one class (number 0 = head), but `detect.py` and the other apps use the COCO class names and show it as `person`.

## Limitations

- The input sizes 320×320, 480×480 and 512×512 have been verified.
- Only the detection model YOLO26n is covered. Segmentation and pose models, and the sizes s and up, have not been tried.
- The Edge TPU and the CPU give slightly different outputs. The mAP differs by 0.3 points at most.
- For the COCO model with 480 input and weights per output channel, QAT did not help ([Results](#qat-results)). It did for the [head detector](#head).
- An experiment replacing the backbone with MobileNetV4 Conv-S fell short of this YOLO26n and was stopped ([record](../technical/yolo26_mnv4.md)).
