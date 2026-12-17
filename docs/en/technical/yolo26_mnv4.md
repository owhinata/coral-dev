# YOLO26 with a MobileNetV4 backbone (experiment)

A record of an experiment that replaced the YOLO26n backbone with MobileNetV4 Conv-S, trained it on COCO and ran it on the Edge TPU. It fell short of [YOLO26n at 480 input](../development/yolo26.md) in both speed and accuracy, so it was stopped here. The experiment's code is not in the repository; the settings needed to reproduce it are on this page.

## Conclusion

| Model | Input | One image (board) | mAP50-95 (Edge TPU, 500 images) | mAP50-95 (int8 on the PC, 4952 images) |
|---|---|---|---|---|
| **YOLO26n (this repository's default)** | 480 | **24.8 ms** | **38.46** | **34.05** |
| YOLO26 + MobileNetV4 Conv-S | 640 | 32.4 ms | 36.17 | 32.77 |

- Both are int8 with weights quantized per output channel, compiled with Edge TPU Compiler 16.0, and the whole model is mapped to one Edge TPU subgraph.
- The MobileNetV4 model takes 32.4 ms per image, which leaves almost no margin in a camera frame (33.3 ms).
- Its float accuracy after training (36.5 at 640 input) is lower than that of the original YOLO26n (40.9 at the same 640), and it loses more in quantization (the gap between float and int8) than YOLO26n. Neither QAT nor another input size was expected to catch up with YOLO26n.

## Motivation

When the experiment started (compiler 14.1), the attention of YOLO26n could not be mapped to the Edge TPU and was computed on the CPU (about 20 ms per image). A conv-only backbone without the attention would put the whole model on the Edge TPU, and the time saved could go into 640 input.

Later, compiler 16.0 mapped the YOLO26n attention to the Edge TPU as well. Weights per output channel also started to work correctly, and YOLO26n became both faster and more accurate.

## Model

The neck and head of YOLO26n are kept, and only the backbone is replaced.

- **Backbone**: the stem and the first four stages of `mobilenetv4_conv_small.e2400_r224_in1k` from [timm](https://huggingface.co/timm/mobilenetv4_conv_small.e2400_r224_in1k) (ImageNet weights). It gives features at strides 8, 16 and 32 (64, 96 and 128 channels).
- **Attention**: removed. At 640 input the attention covers 400 positions, which in the design of the time (computed on the CPU) was expected to take more than 25 ms per image.
- **Activation**: ReLU in the neck and head too. Measured on untrained models, it was faster on the Edge TPU than SiLU (6.82 → 5.05 ms at 320 input).
- **Parameters**: 2.33 M (YOLO26n: 2.4 M).

The Ultralytics model definition (YAML):

```yaml
# YOLO26n neck and head on a MobileNetV4 Conv-S backbone, ReLU, no attention.
nc: 80
end2end: True
reg_max: 1
activation: torch.nn.ReLU()
scales:
  n: [0.50, 0.25, 1024]
backbone:
  - [-1, 1, TorchVision, [128, True]] # 0 MobileNetV4 Conv-S (ImageNet weights)
  - [0, 1, Index, [64, 0]] # 1 P3/8
  - [0, 1, Index, [96, 1]] # 2 P4/16
  - [0, 1, Index, [128, 2]] # 3 P5/32
  - [-1, 1, SPPF, [1024, 5, 3, True]] # 4
head:
  - [-1, 1, nn.Upsample, [None, 2, "nearest"]]
  - [[-1, 2], 1, Concat, [1]]
  - [-1, 2, C3k2, [512, True]] # 7
  - [-1, 1, nn.Upsample, [None, 2, "nearest"]]
  - [[-1, 1], 1, Concat, [1]]
  - [-1, 2, C3k2, [256, True]] # 10 (P3/8)
  - [-1, 1, Conv, [256, 3, 2]]
  - [[-1, 7], 1, Concat, [1]]
  - [-1, 2, C3k2, [512, True]] # 13 (P4/16)
  - [-1, 1, Conv, [512, 3, 2]]
  - [[-1, 4], 1, Concat, [1]]
  - [-1, 2, C3k2, [1024, True]] # 16 (P5/32)
  - [[10, 13, 16], 1, Detect, [nc]]
```

The following module was put into Ultralytics under the name `TorchVision`, which Ultralytics treats as a backbone with several outputs.

```python
import timm
import torch.nn as nn
import ultralytics.nn.tasks as tasks


class MNv4(nn.Module):
    """-> [P3 (64 ch, stride 8), P4 (96, stride 16), P5 (128, stride 32)]."""

    def __init__(self, pretrained=True):
        super().__init__()
        m = timm.create_model('mobilenetv4_conv_small.e2400_r224_in1k', pretrained=bool(pretrained))
        self.stem = nn.Sequential(m.conv_stem, m.bn1)
        self.blocks = m.blocks[:4]

    def forward(self, x):
        x = self.stem(x)
        y = []
        for i, b in enumerate(self.blocks):
            x = b(x)
            if i in (1, 2):
                y.append(x)
        return y + [x]


tasks.TorchVision = MNv4
```

## Training

- **Data**: COCO train2017 (with annotations), laid out in the Ultralytics format.
- **Settings**: `YOLO('yolo26n-mnv4.yaml').train(data=..., imgsz=640, epochs=100, batch=64, pretrained=False)`. The backbone starts from timm's ImageNet weights, the neck and head from scratch.
- **Machine**: Ryzen AI Max+ 395 (Radeon 8060S, ROCm). One epoch took about 33 minutes, 100 epochs 54.9 hours.

Validation during training (Ultralytics, COCO val 4952 images, 640 input, float). `end2end` is off in the checkpoints, so these values are for the one-to-many head with NMS.

| Epoch | mAP50 | mAP50-95 |
|---|---|---|
| 3 | 24.7 | 14.4 |
| 14 | 43.8 | 29.5 |
| 25 | 45.4 | 31.0 |
| 31 | 46.3 | 31.7 |
| 94 | 52.0 | 36.3 |
| 100 | 52.2 | 36.5 |

## Conversion

The flow is the same as in the [YOLO26n app](../development/yolo26.md): through ONNX, then to TensorFlow with our own translator (`onnx_tf.py`), then to an int8 TFLite model with uint8 input and output.

- **Turn `end2end` on before `fuse()`**: `end2end` is off in the training checkpoints. `fuse()` then makes Ultralytics drop the one-to-one head (the one that needs no NMS), and the model is converted with the one-to-many head.
- **Weights per tensor do not work**: after folding BatchNorm into the convolutions, the size of the weights varies widely between the channels of MobileNetV4's depthwise convolutions. With one scale per weight tensor most channels were rounded to zero and the mAP dropped to almost 0. Moving channel scales between neighbouring layers (cross-layer equalization, which does not change the float results) recovered only part of it.

Comparison with the weights after 3 epochs (PC, first 500 images, mAP50-95):

| Quantization | mAP50-95 |
|---|---|
| float (one-to-one head) | 16.75 |
| int8, weights per tensor | 0.10 |
| int8, weights per tensor + moved scales | 5.77 |
| int8, weights per output channel | 11.59 |

With compiler 14.1, weights per output channel did not work correctly for YOLO26n. For this model, however, with the weights after 3 epochs the Edge TPU and the PC differed by 0.01 points. The final weights were compiled with 16.0.

## Results

### Speed (untrained models)

Measured when the experiment started, to choose the design: untrained weights, compiler 14.1, weights per tensor. The times are Edge TPU inference times from `benchmark_model`, without post-processing.

| Design | Input | Edge TPU (ms) |
|---|---|---|
| MobileNetV4 + YOLO26 neck and head (SiLU) | 320 | 6.82 |
| Same (ReLU) | 320 | 5.05 |
| Same (ReLU) | 416 | 8.05 |
| Same (ReLU) | 640 | 15.92 |

### Accuracy and speed (trained)

| Point | float (PC, 500 images) | int8 (PC, 500 images) | int8 (Edge TPU, 500 images) | int8 (PC, 4952 images) |
|---|---|---|---|---|
| Epoch 25 | 33.70 | 28.63 | — | — |
| Epoch 100 (final) | — | — | 36.17 | 32.77 |

For the model with the final weights, on the board:

- **Edge TPU**: all 170 operations were mapped to one Edge TPU subgraph, and the 2.87 MiB of weights fit into the SRAM.
- **One image**: 32.4 ms (inference 29.5 ms, post-processing 2.8 ms), over the first 200 evaluation images at threshold 0.25.
- **Slower than the untrained model**: 29.5 ms of inference is almost twice the 15.92 ms measured for the untrained model with `benchmark_model`. The final model differs in the compiler (16.0), the weight quantization (per output channel) and the way it was measured (run from Python); which of these matters has not been examined.
