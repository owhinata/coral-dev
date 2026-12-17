# YOLO26n

An app for running YOLO26n, the smallest model of [Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/), on the Edge TPU. It splits the pretrained model into three int8 TFLite models on the PC, compiles them for the Edge TPU and deploys them to the board.

YOLO26n has two attention blocks that the Edge TPU cannot run. This app cuts the model at both: the three conv-only segments run on the Edge TPU and the attention runs on the board's CPU through LiteRT. At 320×320 input, the Edge TPU inference takes 13.1 ms for the three segments together, and about 17 ms per image including the Python code around it ([Results](#results)).

!!! warning "License"
    The Ultralytics code and pretrained weights are AGPL-3.0. The same license applies to models converted from them, so this repository contains no converted models. They are only created in the build directory.

## Layout

| File | Content |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/CMakeLists.txt) | Environment, data, conversion, compilation, deployment, ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/requirements.txt) | Conversion environment on the PC (PyTorch, Ultralytics, TensorFlow) |
| [src/model.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/model.py) | The three-way split and the simulated quantization |
| [src/onnx_tf.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/onnx_tf.py) | ONNX → TensorFlow translation (for conv-only graphs) |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/convert.py) | Pretrained model → three int8 TFLite models |
| [src/convert_attention.py](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/convert_attention.py) | The two attentions → float TFLite models for the CPU |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/prepare_data.py) | COCO → calibration and evaluation arrays |
| [src/yolo26.py](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/yolo26.py) | Runtime (three segments + attention + post-processing), used on the board and the PC |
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

- `yolo26n_320_a.tflite`, `_b.tflite`, `_c.tflite` — int8 models (for the CPU)
- `yolo26n_320_a_edgetpu.tflite`, `_b_edgetpu.tflite`, `_c_edgetpu.tflite` — for the Edge TPU
- `yolo26n_320_s10.tflite`, `_s22.tflite` — float models of the two attentions (for the CPU)
- `yolo26n_320.json` — the input and output tensors of each segment

The input size can be changed with `cmake -DSIZE=<value>` (a multiple of 32). Only the default, 320, has been verified.

## Deploy and run

```bash
cmake --build build/yolo26 --target deploy    # models and scripts to the board
cmake --build build/yolo26 --target run       # detect objects in a sample image on the Edge TPU
cd build/yolo26 && ctest -V                   # detect on the Edge TPU and on the CPU
```

Example output of `run`. The first inference is slower because the weights are written to the Edge TPU. The values in parentheses are the parts (segment A, attention, segment B, segment C, post-processing).

```
27.2 ms  (a 10.2, attention 2.2, b 10.6, c 2.7, decode 1.4)
17.0 ms  (a 6.2, attention 1.4, b 6.6, c 1.6, decode 1.2)
17.1 ms  (a 6.3, attention 1.3, b 6.7, c 1.5, decode 1.2)
17.0 ms  (a 6.2, attention 1.3, b 6.7, c 1.5, decode 1.2)
17.2 ms  (a 6.2, attention 1.4, b 6.6, c 1.7, decode 1.2)
person: 0.97 [14, 15, 505, 600]
tie: 0.50 [217, 410, 301, 539]
```

The image with the boxes drawn is saved as `~/work/yolo26/result.jpg` on the board. To try another image, run the following on the board. `--cpu` runs the int8 models on the CPU.

```bash
cd ~/work/yolo26
~/.litert/bin/python detect.py --model yolo26n_320 --input <image> --output result.jpg
```

In your own program, use [`Detector`](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/yolo26.py#L157).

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

### 1. Split into three at the attention blocks {#split}

YOLO26n applies self-attention twice (layers 10 and 22) to the stride-32 feature map (10×10 at 320 input). Self-attention uses matrix products and a softmax, which the Edge TPU cannot run. Compiling the whole model as it is stops the compiler with an internal error.

Removing the attention without retraining drops the float mAP from 29.6 to 18.6. So the attention stays, and the model is cut before and after it ([`QSplit`](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/model.py#L149)).

```
Segment A (Edge TPU): image → f4, f6, a10, b10, qkv10, pev10
          CPU       : s10 = attention(qkv10, pev10)
Segment B (Edge TPU): f4, f6, a10, b10, s10 → box8, cls8, box16, cls16, cc22, bn22, qkv22, pev22
          CPU       : s22 = attention(qkv22, pev22)
Segment C (Edge TPU): cc22, bn22, s22 → box32, cls32
```

- `qkv` holds the query, key and value of every position, `pev` the positional term. The CPU computes only `value × softmax(query・key) + pev`; all convolutions around it are in the Edge TPU segments. It covers 100 positions and 2 heads.
- Each attention is a small float TFLite model that LiteRT runs on the CPU ([convert_attention.py](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/convert_attention.py#L18), [`Attention`](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/yolo26.py#L77)). It takes the uint8 `qkv` and `pev` of one segment and gives the uint8 `s` that the next segment takes as it is, so the conversion to float, the attention and the conversion back to uint8 are a single LiteRT call. Both attentions together take about 1.3 ms on the board's CPU.
- `box*` / `cls*` are the head outputs for the strides 8, 16 and 32 (distances to the four box edges, and the probabilities of the 80 classes).
- The three models are compiled in one call (co-compilation). Their weights total 2.85 MiB and fit into the Edge TPU's SRAM together, so switching between segments does not reload weights.

### 2. Replace tensor slices by convolutions

The original model often splits a convolution's output in two along the channels (`chunk` / `split`). In TFLite that becomes `STRIDED_SLICE` or `SPLIT`, which gets in the way of mapping to the Edge TPU. This app splits the convolution before the slice into two: one that produces only the first half of the channels and one that produces the second half ([`part`](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/model.py#L112)). The result is the same.

### 3. Translate ONNX to TensorFlow with our own code

[onnx2tf](https://github.com/PINTO0309/onnx2tf) puts `TRANSPOSE` around concatenations, and the Edge TPU compiler (14.1 and 16.0 alike) leaves everything after the first one to the CPU. The segments use only nine kinds of operations, so a small translator builds every tensor as NHWC from the start ([onnx_tf.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/onnx_tf.py)). The result contains no `TRANSPOSE`.

Upsampling uses `tf.compat.v1.image.resize_nearest_neighbor`: the `RESIZE_NEAREST_NEIGHBOR` that `tf.image.resize` produces has a newer operation version, which compiler 14.1 rejected.

### 4. Quantize the weights per tensor {#per-tensor}

By default the TFLite converter quantizes convolution weights with a separate scale per output channel. Such models compile, but on the Edge TPU the results differed widely from the CPU (by up to 187 steps in the class outputs) and objects that are not there were detected. With one scale per weight tensor ([convert.py](https://github.com/owhinata/coral-dev/blob/77312fdc41de2d32296a4ea5cc14d89231e81845/apps/yolo26/src/convert.py#L57)), the outputs of the Edge TPU and the CPU matched exactly in the segment examined.

This costs about 2 points of accuracy (mAP on the PC 27.7 → 25.5). [QAT](#qat) recovers part of it.

The problem was in compiler 14.1. With 16.0 the Edge TPU results nearly match the CPU with a scale per output channel as well (mAP50-95 on the board's 500 images):

| Weight scales | 14.1 (Edge TPU) | 16.0 (Edge TPU) | CPU (int8) |
|---|---|---|---|
| per output channel | 26.65 | 30.75 | 30.94 |
| per tensor (this app) | 29.25 | 29.25 | — |

This app stays with one scale per tensor because QAT trains for it (converting the QAT weights with a scale per output channel drops to 28.05).

### 5. Post-processing

The YOLO26 head is trained to give exactly one box per object. No NMS is needed; the boxes are simply taken in order of probability ([`Detector.detect`](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/yolo26.py#L199)).

The Edge TPU compiler reorders a model's inputs and outputs and drops their names. `convert.py` therefore records the shape, scale and zero point of every tensor in the JSON file, and the runtime finds the tensors by those three values ([`Segment.find`](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/yolo26.py#L123)).

The quantized operations are `CONV_2D`, `DEPTHWISE_CONV_2D`, `LOGISTIC`, `MUL`, `ADD`, `CONCATENATION`, `MAX_POOL_2D`, `RESIZE_NEAREST_NEIGHBOR`, `PAD` and `QUANTIZE`; all 386 of the three segments are mapped to the Edge TPU.

## Quantization-aware training (QAT) {#qat}

[qat.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/qat.py) fine-tunes the model to recover accuracy lost in quantization. It is optional and runs on a machine with a GPU.

- **Simulated quantization**: the forward pass applies the same quantization as the TFLite converter (symmetric int8 weights per tensor, 8 bits over a min/max range per activation tensor, 1/256 steps after a sigmoid) ([`QC`](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/model.py#L88)). The backward pass passes straight through it. Before training the simulated int8 mAP is 29.1, close to the 29.4 of the real int8 model (same 500 images).
- **Distillation**: the model learns to reproduce the head outputs (boxes and class scores) of the original float model. No labels are needed, so COCO train2017 (about 117,000 images) is used without its annotations.
- **Output**: ordinary float weights. The quantization itself is done by `convert.py`, as without training.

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

With `QAT_WEIGHTS` set, `yolo26n_320_qat_{a,b,c}.tflite`, their `_edgetpu.tflite` versions and `yolo26n_320_qat.json` are built as well and become part of the deployment, `evaluate`, `evaluate-board` and ctest (`detect-qat-edgetpu`).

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

As in the [MobileNetV4 app](mobilenetv4.md#edge-tpu), the 16.0 that Ultralytics redistributes is used. Steps 3 and 4 of the conversion above were made for the limits of 14.1, used earlier. Step 3 is still needed with 16.0. Step 4 is not, but is kept for the reason given [above](#per-tensor).

## Results {#results}

Measured on the Coral Dev Board (Debian 13, kernel 7.3, LiteRT 2.4.2) at 320×320 input on COCO val2017.

### Accuracy (mAP50-95)

| Model | All 4952 images (PC) | First 500 images (PC) | First 500 images (Edge TPU) |
|---|---|---|---|
| YOLO26n (float, original model) | 29.57 | 32.79 | — |
| YOLO26n (int8, no training) | 25.44 | 29.39 | 29.25 |
| YOLO26n (int8, QAT) | 27.16 | 30.35 | 30.35 |

- The mAP Ultralytics publishes for YOLO26n is for 640×640 input. At 320×320 the original float model reaches 29.6.
- The float model split in three gives the same outputs as the original model (and the same mAP, 29.57). All of the accuracy loss comes from quantization.
- The mAP on the Edge TPU and on the PC (the same int8 models on the CPU) agree within 0.1 points.
- The int8 model with per-channel weights reaches 27.73 on the PC but does not work correctly on the Edge TPU ([4. Quantize the weights per tensor](#per-tensor)).

### Speed

| Item | Edge TPU (ms) | CPU, 4 threads (ms) |
|---|---|---|
| Segment A | 6.59 | 24.80 |
| Segment B | 5.69 | 19.04 |
| Segment C | 0.84 | 1.76 |
| Three segments together | 13.1 | 45.6 |

These are `benchmark_model` averages. Processing one image with `yolo26.py` (Python) takes about 17 ms on the Edge TPU: 6.3 ms for segment A, 1.3 ms for the attention (twice), 6.7 ms for segment B, 1.5 ms for segment C and 1.5 ms for post-processing (average over the 500 evaluation images, 17.4 ms in total). The same int8 models on the CPU take about 52 ms.

With the attention computed in NumPy it took about 21 ms per image (4.3 ms for the attention).

!!! note "CPU frequency"
    The default `schedutil` governor switches the board's CPU between 1.0 GHz and 1.5 GHz by load. With the attention in LiteRT the CPU is idle more of the time, and it can stay at 1.0 GHz even while images are processed back to back. All the Python code is then slower, about 20 ms per image. The values above are at 1.5 GHz (`performance`).

The tensors between the segments stay uint8 instead of going through float ([`Segment`](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/yolo26.py#L100)). Only where the output of one segment and the input of the next have different scales, a 256-entry table converts between them. The class probabilities are also compared with the threshold as uint8, and only the positions that pass are converted to float. An implementation that converted every tensor to float and back took about 34 ms per image.

## Use in edgetpuvision {#edgetpuvision}

With [edgetpuvision](edgetpuvision.md), the camera image is run through YOLO26n and shown on HDMI or in a browser, with this app's models in place of edgetpuvision's SSD MobileNet V2.

```bash
cmake --build build/edgetpuvision --target deploy                # first edgetpuvision itself
cmake --build build/yolo26 --target run-edgetpuvision            # full screen on HDMI (Ctrl-C to stop)
cmake --build build/yolo26 --target run-edgetpuvision-server     # stream to a browser: http://<board IP>:4664/ (Ctrl-C to stop)
cd build/yolo26 && ctest -R edgetpuvision                        # 10 s without a display, checks that inference took place
```

- edgetpuvision's launcher runs [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/399bfef8cb8936cc7d7f2db3483ba89fb54c9f8d/apps/yolo26/src/edgetpuvision_detect.py) (see [Running apps kept outside edgetpuvision](edgetpuvision.md#external-app)). For every frame, edgetpuvision hands an image scaled to the model's input size to [`render_gen`](https://github.com/owhinata/coral-dev/blob/399bfef8cb8936cc7d7f2db3483ba89fb54c9f8d/apps/yolo26/src/edgetpuvision_detect.py#L26), which detects with `yolo26.py` and draws with the same overlay as for SSD. edgetpuvision itself is unchanged.
- The `run-edgetpuvision` targets deploy this app first. edgetpuvision is another project and is not deployed automatically.
- The model is `yolo26n_320_qat` if the QAT model was built (`-DQAT_WEIGHTS=...`), `yolo26n_320` otherwise ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/399bfef8cb8936cc7d7f2db3483ba89fb54c9f8d/apps/yolo26/CMakeLists.txt#L184-L204)).
- `--threshold` defaults to 0.25. The labels are built in, so `--labels` is not needed. For other arguments, call the launcher directly ([example](edgetpuvision.md#external-app)).

| How | Measured (1280x960, QAT model) |
|---|---|
| No display (`--displaymode none`, as in `ctest -R edgetpuvision`) | inference 30 fps, CPU about 75 % |
| `run-edgetpuvision-server` | inference 30 fps, stream 30 fps (4 Mbit/s), CPU about 250 % (of which color conversion and x264 for the stream about 175 %) |

One frame takes about 20 ms, which keeps up with the camera's 30 fps. Showing on HDMI (`--displaymode fullscreen`) has not been verified: HDMI was disconnected at the time.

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
- **Test**: the 2-second video that Ultralytics uses to test its Solutions (people walking, 640x360) is downloaded at configure time and deployed ([CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/CMakeLists.txt#L48-L55)). The people in it walk up and down, so the test uses the horizontal line across the middle (`--line 0,0.5,1,0.5`), runs the counter on the video with `--source` and no display, and checks that people were counted (IN 2, OUT 2 with the training-free model).

| How | Measured (1280x960, camera) |
|---|---|
| `run-counter-server` | stream 29.9 fps, CPU about 260 % (`run-edgetpuvision-server`, detection only: about 250 %) |

Tracking and counting add about 10 points of CPU.

## Limitations

- Only the 320×320 input size has been verified.
- Only the detection model YOLO26n is covered. Segmentation and pose models, and the sizes s and up, have not been tried.
- Inside segment B a few layers still give slightly different values on the Edge TPU and the CPU. This does not affect the mAP.
