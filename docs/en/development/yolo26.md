# YOLO26n

An app for running YOLO26n, the smallest model of [Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/), on the Edge TPU. It converts the pretrained model into one int8 TFLite model on the PC, compiles it for the Edge TPU and deploys it to the board.

YOLO26n has two attention blocks. Edge TPU Compiler 16.0 maps the attention's operations (matrix products and softmax) to the Edge TPU as well, so the whole model, attention included, runs on the Edge TPU. At 320×320 input, one image takes about 12 ms including the post-processing in Python ([Results](#results)).

!!! warning "License"
    The Ultralytics code and pretrained weights are AGPL-3.0. The same license applies to models converted from them, so this repository contains no converted models. They are only created in the build directory.

## Layout

| File | Content |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/CMakeLists.txt) | Environment, data, conversion, compilation, deployment, ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/requirements.txt) | Conversion environment on the PC (PyTorch, Ultralytics, TensorFlow) |
| [src/model.py](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/model.py) | The model rebuilt (conv-only segments + attention) and the simulated quantization |
| [src/onnx_tf.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/onnx_tf.py) | ONNX → TensorFlow translation (for conv-only graphs) |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/convert.py) | Pretrained model → one int8 TFLite model (attention included) |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/prepare_data.py) | COCO → calibration and evaluation arrays |
| [src/yolo26.py](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/yolo26.py) | Runtime (model + post-processing), used on the board and the PC |
| [src/detect.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/detect.py) | Detect objects in one image on the board |
| [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/399bfef8cb8936cc7d7f2db3483ba89fb54c9f8d/apps/yolo26/src/edgetpuvision_detect.py) | App for detecting in the camera image with [edgetpuvision](edgetpuvision.md) |
| [src/edgetpuvision_counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/edgetpuvision_counter.py) / [tracker.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/tracker.py) / [counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/counter.py) | App that counts objects crossing a line ([Counting objects](#counter)) |
| [src/board_eval.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/board_eval.py) | Run the detector over the evaluation images on the board |
| [src/evaluate.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/evaluate.py) / [coco.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/coco.py) | mAP measurement (PC) |
| [src/qat.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/qat.py) | Quantization-aware training (optional, on a machine with a GPU) |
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

- `yolo26n_320.tflite` — int8 model (for the CPU)
- `yolo26n_320_edgetpu.tflite` — for the Edge TPU
- `yolo26n_320.json` — the output tensors

The input size can be changed with `cmake -DSIZE=<value>` (a multiple of 32). The default 320 and 512 have been verified ([512 input](#size512)).

## Deploy and run

```bash
cmake --build build/yolo26 --target deploy    # models and scripts to the board
cmake --build build/yolo26 --target run       # detect objects in a sample image on the Edge TPU
cd build/yolo26 && ctest -V                   # detect on the Edge TPU and on the CPU
```

Example output of `run`. The first inference is slower because the weights are written to the Edge TPU. The values in parentheses are the parts (inference, post-processing).

```
19.6 ms  (inference 18.1, decode 1.4)
11.4 ms  (inference 10.3, decode 1.1)
11.4 ms  (inference 10.3, decode 1.1)
11.3 ms  (inference 10.2, decode 1.1)
11.7 ms  (inference 10.5, decode 1.1)
person: 0.97 [14, 20, 507, 600]
tie: 0.50 [217, 410, 301, 536]
```

The image with the boxes drawn is saved as `~/work/yolo26/result.jpg` on the board. To try another image, run the following on the board. `--cpu` runs the int8 model on the CPU ([Running on the CPU](#cpu)).

```bash
cd ~/work/yolo26
~/.litert/bin/python detect.py --model yolo26n_320 --input <image> --output result.jpg
```

In your own program, use [`Detector`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/yolo26.py#L74).

```python
from PIL import Image
from yolo26 import Detector, letterbox

det = Detector('yolo26n_320')                    # Edge TPU; edgetpu=False for the CPU
image, scale, pad_x, pad_y = letterbox(Image.open('input.jpg'), det.size)
for x1, y1, x2, y2, score, cls in det.detect(image, conf=0.25):
    ...                                          # coordinates are pixels of the model input (320×320)
```

### Accuracy on the board

Copy the evaluation images (500 images, about 150 MB) to the board; the PC then scores the detections the board prints. The board needs no `pycocotools`.

```bash
cmake --build build/yolo26 --target deploy-eval
cmake --build build/yolo26 --target evaluate-board
```

## What the conversion does

### 1. Cut into segments around the attention {#split}

YOLO26n applies self-attention twice (layers 10 and 22) to the stride-32 feature map (10×10 at 320 input). This app cuts the model into three segments before and after the attention. The segments are translated to TensorFlow as conv-only graphs (steps 2 and 3), the attention is written in TensorFlow directly, and everything is joined into one model ([`QSplit`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/model.py#L152), [convert.py](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/convert.py#L91)).

```
Segment A : image → f4, f6, a10, b10, q10, k10, v10, pev10
Attention : s10 = v10 × softmax(q10・k10) + pev10
Segment B : f4, f6, a10, b10, s10 → box8, cls8, box16, cls16, cc22, bn22, q22, k22, v22, pev22
Attention : s22 = v22 × softmax(q22・k22) + pev22
Segment C : cc22, bn22, s22 → box32, cls32
```

- `q`, `k` and `v` are the query, key and value of every position, `pev` the positional term. The attention covers 100 positions (at 320 input) and 2 heads.
- The attention is written with `RESHAPE`, `TRANSPOSE`, `BATCH_MATMUL` and `SOFTMAX` only ([`attention`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/convert.py#L47)). Compiler 16.0 maps all of them to the Edge TPU.
- The original model computes `q`, `k` and `v` with one convolution and slices its output. This app computes each of them with a convolution of its own instead (the idea of step 2, [`tpu_parts`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/model.py#L272)). The attention's scale 1/√d is folded into the weights of the `q` convolution.
- `box*` / `cls*` are the head outputs for the strides 8, 16 and 32 (distances to the four box edges, and the probabilities of the 80 classes).
- Removing the attention without retraining drops the float mAP from 29.6 to 18.6, so the attention has to stay.

!!! note "The earlier design (compiler 14.1)"
    Compiler 14.1 cannot map the attention to the Edge TPU; compiling the whole model stopped it with an internal error. Earlier, therefore, the three segments were separate Edge TPU models, and LiteRT computed the attention on the board's CPU. That took about 17 ms per image (14.5 ms for the three segments, 1.3 ms for the attention, 1.5 ms for post-processing); one model takes about 12 ms. At 512 input, the attention alone took 6.5 ms on the CPU.

### 2. Replace tensor slices by convolutions

The original model often splits a convolution's output in two along the channels (`chunk` / `split`). In TFLite that becomes `STRIDED_SLICE` or `SPLIT`, which gets in the way of mapping to the Edge TPU. This app splits the convolution before the slice into two: one that produces only the first half of the channels and one that produces the second half ([`part`](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/model.py#L112)). The result is the same.

### 3. Translate ONNX to TensorFlow with our own code

[onnx2tf](https://github.com/PINTO0309/onnx2tf) puts `TRANSPOSE` around concatenations, and the Edge TPU compiler (14.1 and 16.0 alike) leaves everything after the first one to the CPU. The segments use only nine kinds of operations, so a small translator builds every tensor as NHWC from the start ([onnx_tf.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/onnx_tf.py)). The segments contain no `TRANSPOSE`. The attention is written in TensorFlow without going through ONNX, so the translator handles the conv segments only.

Ultralytics' export (`yolo export format=edgetpu`, which uses onnx2tf) also maps the attention to the Edge TPU at 320 and 512 input. Its model, however, has 350 convolutions (this app: 107) as well as `STRIDED_SLICE` and others, and its inference on the board took 27.3 ms at 320 and 64.7 ms at 512 (this app: 10.5 ms and 27.7 ms).

Upsampling uses `tf.compat.v1.image.resize_nearest_neighbor`: the `RESIZE_NEAREST_NEIGHBOR` that `tf.image.resize` produces has a newer operation version, which compiler 14.1 rejected.

### 4. Quantize the weights per tensor {#per-tensor}

By default the TFLite converter quantizes convolution weights with a separate scale per output channel. Such models compile, but on the Edge TPU the results differed widely from the CPU (by up to 187 steps in the class outputs) and objects that are not there were detected. With one scale per weight tensor ([convert.py](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/convert.py#L115)), the outputs of the Edge TPU and the CPU matched exactly in the segment examined.

This costs about 2 points of accuracy (mAP on the PC 27.7 → 25.5). [QAT](#qat) recovers part of it.

The problem was in compiler 14.1. With 16.0 the Edge TPU results nearly match the CPU with a scale per output channel as well (mAP50-95 on the board's 500 images):

| Weight scales | 14.1 (Edge TPU) | 16.0 (Edge TPU) | CPU (int8) |
|---|---|---|---|
| per output channel | 26.65 | 30.75 | 30.94 |
| per tensor (this app) | 29.25 | 29.25 | — |

This app stays with one scale per tensor because QAT trains for it (converting the QAT weights with a scale per output channel drops to 28.05). The table was measured with the earlier three-segment design.

### 5. Post-processing

The YOLO26 head is trained to give exactly one box per object. No NMS is needed; the boxes are simply taken in order of probability ([`Detector.detect`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/yolo26.py#L130)). The class probabilities are compared with the threshold as uint8, and only the positions that pass are converted to float.

The Edge TPU compiler reorders a model's outputs and drops their names. `convert.py` therefore records the shape, scale and zero point of every output in the JSON file, and the runtime finds the outputs by those three values ([`Detector.find`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/yolo26.py#L102)).

The quantized operations are `CONV_2D`, `DEPTHWISE_CONV_2D`, `LOGISTIC`, `MUL`, `ADD`, `CONCATENATION`, `MAX_POOL_2D`, `RESIZE_NEAREST_NEIGHBOR`, `PAD` and `QUANTIZE` (the segments) and `RESHAPE`, `TRANSPOSE`, `BATCH_MATMUL` and `SOFTMAX` (the attention); all 392 are mapped to one Edge TPU subgraph. The weights take 3.08 MiB and all fit into the Edge TPU's SRAM.

### 6. Running on the CPU {#cpu}

LiteRT uses XNNPACK by default, but XNNPACK's int8 `BATCH_MATMUL` gets the attention wrong: the mAP on the PC dropped from 29.6 to 17.9 (first 500 images). `--cpu` and the evaluation on the PC therefore run without XNNPACK ([`Detector`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/yolo26.py#L91)), which makes the CPU slower: about 100 ms per image on the board. This does not concern the Edge TPU.

## Quantization-aware training (QAT) {#qat}

[qat.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/qat.py) fine-tunes the model to recover accuracy lost in quantization. It is optional and runs on a machine with a GPU.

- **Simulated quantization**: the forward pass applies the same quantization as the TFLite converter (symmetric int8 weights per tensor, 8 bits over a min/max range per activation tensor, 1/256 steps after a sigmoid) ([`QC`](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/model.py#L88)). The backward pass passes straight through it. Before training the simulated int8 mAP is 29.1, close to the 29.4 of the real int8 model (same 500 images).
- **Distillation**: the model learns to reproduce the head outputs (boxes and class scores) of the original float model. No labels are needed, so COCO train2017 (about 117,000 images) is used without its annotations.
- **Output**: ordinary float weights. The quantization itself is done by `convert.py`, as without training.
- **Attention**: computed in float during training. The Edge TPU model computes it in int8 too, which differs slightly from the training, but the gain of QAT remains ([Results](#results)).

### Steps

Put the scripts from `src/` and the arrays made by `prepare_data.py` on the training machine. The training images are downloaded with [fetch_coco.py](https://github.com/owhinata/coral-dev/blob/eaebfc0d73daf60e2e650100e589ab5c4654369e/apps/mobilenetv4/src/fetch_coco.py) of the MobileNetV4 app.

```bash
# from the PC to the training machine
scp apps/yolo26/src/{qat,model,coco,yolo26}.py apps/mobilenetv4/src/fetch_coco.py \
    apps/yolo26/requirements-qat.txt <host>:yolo26/
ssh <host> mkdir -p yolo26/data/annotations
scp build/yolo26/data/{calib320_uint8,val320_uint8,val320_meta}.npy <host>:yolo26/data/
scp build/yolo26/data/annotations/instances_val2017.json <host>:yolo26/data/annotations/

# on the training machine (install PyTorch and torchvision for your GPU first)
cd yolo26
pip install -r requirements-qat.txt
python fetch_coco.py coco                       # COCO train2017, 18 GB
python qat.py --images coco --data data --out qat.pt

# back on the PC: convert, compile, deploy
scp <host>:yolo26/qat.pt build/yolo26/qat.pt
cmake -B build/yolo26 -S apps/yolo26 -DQAT_WEIGHTS=$PWD/build/yolo26/qat.pt
cmake --build build/yolo26
cmake --build build/yolo26 --target evaluate
cmake --build build/yolo26 --target deploy
```

With `QAT_WEIGHTS` set, `yolo26n_320_qat.tflite`, `yolo26n_320_qat_edgetpu.tflite` and `yolo26n_320_qat.json` are built as well and become part of the deployment, `evaluate`, `evaluate-board` and ctest (`detect-qat-edgetpu`).

`val320_uint8.npy` is 1.5 GB. Only its first 500 images are used, for the progress reports during training.

### Training progress

An example on a Ryzen AI Max+ 395 (Radeon 8060S, ROCm). The default 3 epochs (5496 steps, batch 64) took about 1 hour at about 95 images per second. For installing PyTorch there, see the note in the [MobileNetV4 guide](mobilenetv4.md#qat).

| Point | mAP50-95 with simulated quantization (500 images) |
|---|---|
| Before training | 29.13 |
| 1000 steps | 30.16 |
| 3000 steps | 30.30 |
| 5496 steps (end) | 30.92 |

Another setting of the loss weights and learning rate (class weight 1, learning rate 2e-5, 2 epochs) gave an mAP of 26.77 on all images, 0.4 points below the default setting (27.15).

## Edge TPU compiler

As in the [MobileNetV4 app](mobilenetv4.md#edge-tpu), the 16.0 that Ultralytics redistributes is used. Mapping the attention to the Edge TPU needs 16.0 ([step 1](#split)). Steps 3 and 4 of the conversion above were made for the limits of 14.1, used earlier. Step 3 is still needed with 16.0. Step 4 is not, but is kept for the reason given [above](#per-tensor).

## Results {#results}

Measured on the Coral Dev Board (Debian 13, kernel 7.3, LiteRT 2.4.2, the default `schedutil` CPU governor) at 320×320 input on COCO val2017.

### Accuracy (mAP50-95)

| Model | All 4952 images (PC) | First 500 images (PC) | First 500 images (Edge TPU) |
|---|---|---|---|
| YOLO26n (float, original model) | 29.57 | 32.79 | — |
| YOLO26n (int8, no training) | 25.43 | 29.58 | 29.41 |
| YOLO26n (int8, QAT) | 27.11 | 30.33 | 30.33 |

- The mAP Ultralytics publishes for YOLO26n is for 640×640 input. At 320×320 the original float model reaches 29.6.
- The rebuilt float model (segments + attention) gives the same outputs as the original model (largest difference 3e-5). All of the accuracy loss comes from quantization.
- The mAP on the Edge TPU and on the PC (the same int8 model on the CPU) agree within 0.2 points.
- Computing the attention in int8 costs no accuracy against the earlier three-segment design, which computed it in float on the CPU (Edge TPU 29.25 → 29.41, QAT 30.35 → 30.33).
- The int8 model with per-channel weights reaches 27.73 on the PC but does not work correctly on the Edge TPU ([4. Quantize the weights per tensor](#per-tensor)).

### Speed

| Item | Edge TPU (ms) | CPU (ms) |
|---|---|---|
| Inference | 10.5 | 101.0 |
| Post-processing | 1.5 | 1.2 |
| Total | 12.1 | 102.2 |

Measured with `detect.py` on the same image processed repeatedly (not the first run). Over the 500 evaluation images, one image took 12.8 ms on average (10.9 ms inference). The CPU values are without XNNPACK ([6. Running on the CPU](#cpu)).

### 512 input {#size512}

512×512 input raises the accuracy by 6 to 7 points. As at 320, the whole model is mapped to the Edge TPU and the weights fit into its SRAM.

```bash
cmake -B build/yolo26-512 -S apps/yolo26 -DSIZE=512
cmake --build build/yolo26-512
cmake --build build/yolo26-512 --target deploy      # adds yolo26n_512 to ~/work/yolo26/ on the board
```

| Input | One image (Edge TPU) | All 4952 images (PC) | First 500 images (PC) | First 500 images (Edge TPU) |
|---|---|---|---|---|
| 320 | 12.1 ms | 25.43 | 29.58 | 29.41 |
| 512 | 29.6 ms (inference 27.7 ms) | 32.40 | 36.36 | 35.79 |

Both are int8 without training. Processing the camera image (1280x960) without a display, 512 also infers at 30 fps (the camera's limit), at about 71 % CPU. To use it in edgetpuvision, use the targets of `build/yolo26-512` (`run-edgetpuvision` and so on), or pass `--model ~/work/yolo26/yolo26n_512`. QAT has been trained at 320 only.

## Use in edgetpuvision {#edgetpuvision}

With [edgetpuvision](edgetpuvision.md), the camera image is run through YOLO26n and shown on HDMI or in a browser, with this app's models in place of edgetpuvision's SSD MobileNet V2.

```bash
cmake --build build/edgetpuvision --target deploy                # first edgetpuvision itself
cmake --build build/yolo26 --target run-edgetpuvision            # full screen on HDMI (Ctrl-C to stop)
cmake --build build/yolo26 --target run-edgetpuvision-server     # stream to a browser: http://<board IP>:4664/ (Ctrl-C to stop)
cd build/yolo26 && ctest -R edgetpuvision                        # 10 s without a display, checks that inference took place
```

- edgetpuvision's launcher runs [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/edgetpuvision_detect.py) (see [Running apps kept outside edgetpuvision](edgetpuvision.md#external-app)). For every frame, edgetpuvision hands an image scaled to the model's input size to [`render_gen`](https://github.com/owhinata/coral-dev/blob/399bfef8cb8936cc7d7f2db3483ba89fb54c9f8d/apps/yolo26/src/edgetpuvision_detect.py#L26), which detects with `yolo26.py` and draws with the same overlay as for SSD. edgetpuvision itself is unchanged.
- The `run-edgetpuvision` targets deploy this app first. edgetpuvision is another project and is not deployed automatically.
- The model is `yolo26n_320_qat` if the QAT model was built (`-DQAT_WEIGHTS=...`), `yolo26n_320` otherwise ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/CMakeLists.txt#L174-L191)).
- `--threshold` defaults to 0.25. The labels are built in, so `--labels` is not needed. For other arguments, call the launcher directly ([example](edgetpuvision.md#external-app)).

| How | Measured (1280x960, QAT model) |
|---|---|
| No display (`--displaymode none`, as in `ctest -R edgetpuvision`) | inference 30 fps, CPU about 40 % |
| `run-edgetpuvision-server` | inference 30 fps, stream 30 fps (4 Mbit/s), CPU about 220 % (of which color conversion and x264 for the stream about 175 %) |

One frame takes about 12 ms, well within the camera's 30 fps. Showing on HDMI (`--displaymode fullscreen`) has not been verified: HDMI was disconnected at the time.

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
    --model ~/work/yolo26/yolo26n_320_qat --line 0,0.5,1,0.5 --filter person,car --print'
```

| Option | Meaning |
|---|---|
| `--line X1,Y1,X2,Y2` | The counting line, in fractions of the camera image's width and height (default: a vertical line down the middle, `0.5,0,0.5,1`; the example above uses the horizontal one across the middle) |
| `--filter` | Classes to count (comma-separated, default: all) |
| `--threshold` | Detection score that can start a track (default 0.25) |
| `--print` | Print a line for every count |

- **Tracking** ([tracker.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/tracker.py#L88)): tracking in the manner of ByteTrack, written with NumPy only. Each object has a constant-velocity Kalman filter that predicts its next position, and detections are matched to the predictions by box overlap (IoU): first those scoring 0.25 or more, then the weak ones between 0.1 and 0.25, so an object that is partly hidden and scores lower keeps its track. A new track gets its number once it is matched again in the next frame. Tracks lost for 30 frames are dropped.
- **Counting** ([counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/counter.py#L21)): when the step of an object's centre from the previous frame to this one crosses the line, the object is counted, once. Down across a line wider than tall, or right across a taller one, is IN; the other way is OUT. This is the rule of Ultralytics' ObjectCounter with a line.
- **Test**: the 2-second video that Ultralytics uses to test its Solutions (people walking, 640x360) is downloaded at configure time and deployed ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/CMakeLists.txt#L47-L54)). The people in it walk up and down, so the test uses the horizontal line across the middle (`--line 0,0.5,1,0.5`), runs the counter on the video with `--source` and no display, and checks that people were counted (IN 2, OUT 2 with the training-free model).

| How | Measured (1280x960, camera) |
|---|---|
| `run-counter-server` | stream 30 fps, CPU about 230 % (`run-edgetpuvision-server`, detection only: about 220 %) |

Tracking and counting add about 10 points of CPU.

## Limitations

- The input sizes 320×320 and 512×512 have been verified.
- Only the detection model YOLO26n is covered. Segmentation and pose models, and the sizes s and up, have not been tried.
- The Edge TPU and the CPU give slightly different outputs. The mAP differs by 0.2 points at most.
- QAT trains the attention in float (the Edge TPU computes it in int8).
