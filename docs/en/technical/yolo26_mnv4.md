# YOLO26 with a MobileNetV4 backbone (experiment)

This page records an experiment that replaced the YOLO26n backbone with MobileNetV4 Conv-S, trained the model on COCO and ran it on the Edge TPU. Within what was measured, the model fell short of [YOLO26n at 480 × 480 input](../development/yolo26.md) in both detection time and accuracy, so the experiment was stopped. The code of the experiment is not included in the repository. The settings needed to reproduce it are on this page.

## Conclusion

| Model | Input size | Detection time (board, per image) | mAP50-95 (%) on the Edge TPU, 500 images | mAP50-95 (%) of the int8 model on the PC, 4952 images |
|---|---|---|---|---|
| **YOLO26n (this repository's default)** | 480 × 480 | **24.8 ms** | **38.46** | **34.05** |
| YOLO26 + MobileNetV4 Conv-S | 640 × 640 | 32.4 ms | 36.17 | 32.77 |

The detection time is the sum of the Edge TPU inference time and the post-processing time.

- Both models are int8 with weights quantized per output channel, and were compiled with Edge TPU Compiler 16.0. For both, the whole model is mapped to one Edge TPU subgraph.
- The detection time of the MobileNetV4 model was 32.4 ms per image. This fits within one frame of a 30 fps camera (33.3 ms), but leaves almost no time for other processing.
- After training, its mAP50-95 before quantization (floating point) was 36.5 at 640 × 640 input. This is lower than the value of the original YOLO26n at the same input size (40.9, published by Ultralytics). Its accuracy loss from quantization (the gap between before quantization and int8) was also larger than that of YOLO26n. We therefore judged that neither QAT nor a different input size would bring it up to the accuracy of YOLO26n. This judgment is an estimate; the effect of QAT and of a different input size is unverified.

## Motivation

When the experiment started (compiler 14.1), the attention of YOLO26n could not be mapped to the Edge TPU and was computed on the CPU (about 20 ms per image). Replacing the backbone with a convolution-only one and removing the attention maps the whole model to the Edge TPU. The aim was to use the time saved this way to raise the input size to 640 × 640.

Later, compiler 16.0 mapped the attention of YOLO26n to the Edge TPU as well. The Edge TPU also computed weights quantized per output channel correctly. As a result, within what was measured, YOLO26n had both the shorter detection time and the higher accuracy.

## Model

The neck and head of YOLO26n were kept, and only the backbone was replaced.

- **Backbone**: the stem and the first four stages of `mobilenetv4_conv_small.e2400_r224_in1k` (pretrained on ImageNet) from [timm](https://huggingface.co/timm/mobilenetv4_conv_small.e2400_r224_in1k). It outputs feature maps at strides 8, 16 and 32 (64, 96 and 128 channels).
- **Attention**: removed. At 640 × 640 input, the attention covers 400 positions. In the design of that time (computed on the CPU), it was expected to take more than 25 ms per image.
- **Activation function**: the neck and head also use ReLU. In the measurement on untrained models, ReLU gave a shorter Edge TPU inference time than SiLU (at 320 × 320 input, 6.82 ms with SiLU and 5.05 ms with ReLU).
- **Number of parameters**: 2.33 M (YOLO26n has 2.4 M).

The Ultralytics model definition (YAML) is as follows.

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

The following module replaced `TorchVision` in Ultralytics. Ultralytics treats a module named `TorchVision` as a backbone that outputs several feature maps.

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

- **Data**: COCO train2017 (with annotations), rearranged to match the Ultralytics format.
- **Settings**: `YOLO('yolo26n-mnv4.yaml').train(data=..., imgsz=640, epochs=100, batch=64, pretrained=False)`. The backbone was trained from timm's ImageNet weights, and the neck and head from scratch.
- **Machine**: Ryzen AI Max+ 395 (Radeon 8060S, ROCm). Training took about 33 minutes per epoch and 54.9 hours for 100 epochs.

The following table shows the validation values during training (Ultralytics, COCO val 4952 images, 640 × 640 input, floating-point model before quantization). `end2end` is off in the checkpoints, so these values are for the one-to-many head with NMS.

| Epoch | mAP50 (%) | mAP50-95 (%) |
|---|---|---|
| 3 | 24.7 | 14.4 |
| 14 | 43.8 | 29.5 |
| 25 | 45.4 | 31.0 |
| 31 | 46.3 | 31.7 |
| 94 | 52.0 | 36.3 |
| 100 | 52.2 | 36.5 |

## Conversion

The conversion procedure is the same as in the [YOLO26n app](../development/yolo26.md). The model was exported to ONNX, converted to a TensorFlow model with this repository's converter (`onnx_tf.py`), and then converted to an int8 TFLite model. The input and output are uint8.

- **Turn `end2end` on before calling `fuse()`**: `end2end` is off in the training checkpoints. If `fuse()` is called while it is off, Ultralytics removes the one-to-one head (the head that needs no NMS). As a result, the model is converted with the one-to-many head.
- **Per-tensor weight quantization cannot be used**: after BatchNorm is folded into the convolutions, the magnitude of the weights differs widely between the channels of MobileNetV4's depthwise convolutions. When the weights were quantized per tensor, the weights of most channels were rounded to zero and the mAP dropped to almost 0. Moving channel scales between adjacent layers (cross-layer equalization, which does not change the float results) recovered only part of the accuracy.

The following table compares the values with the weights after 3 epochs (PC, first 500 images).

| Quantization | mAP50-95 (%) |
|---|---|
| Before quantization (floating point, one-to-one head) | 16.75 |
| int8, weights per tensor | 0.10 |
| int8, weights per tensor + cross-layer equalization | 5.77 |
| int8, weights per output channel | 11.59 |

For YOLO26n compiled with compiler 14.1, the results computed with weights quantized per output channel differed widely between the Edge TPU and the CPU ([note in the YOLO26n guide](../development/yolo26.md#per-channel)). For this model, however, measured with the weights after 3 epochs, the mAP50-95 on the Edge TPU and on the PC differed by 0.01 points. The model with the final weights was compiled with 16.0.

## Results

### Speed (untrained models)

These values were measured when the experiment started, to decide the model design. Measurement conditions: untrained weights, compiler 14.1, weights quantized per tensor. The times are Edge TPU inference times measured with `benchmark_model`, and do not include post-processing.

| Design | Input size | Edge TPU inference time (ms) |
|---|---|---|
| MobileNetV4 + YOLO26 neck and head (SiLU) | 320 × 320 | 6.82 |
| Same (ReLU) | 320 × 320 | 5.05 |
| Same (ReLU) | 416 × 416 | 8.05 |
| Same (ReLU) | 640 × 640 | 15.92 |

### Accuracy and speed (trained)

The values in the table are mAP50-95 (%).

| Point | Before quantization (floating point; PC, 500 images) | int8 (PC, 500 images) | int8 (Edge TPU, 500 images) | int8 (PC, 4952 images) |
|---|---|---|---|---|
| Epoch 25 | 33.70 | 28.63 | not measured | not measured |
| Epoch 100 (final) | not measured | not measured | 36.17 | 32.77 |

The following values were measured on the board for the model with the final weights.

- **Edge TPU**: all 170 operations were mapped to one Edge TPU subgraph, and the 2.87 MiB of weights all fit in the Edge TPU's SRAM.
- **Detection time**: 32.4 ms per image (Edge TPU inference 29.5 ms, post-processing 2.8 ms). This is the value for the first 200 evaluation images, processed with a confidence threshold of 0.25.
- **Difference from the untrained model**: the Edge TPU inference time of 29.5 ms is almost twice the 15.92 ms measured for the untrained model with `benchmark_model`. The measurement of the final model differs from that of the untrained model in the compiler (16.0), the weight quantization (per output channel) and the measurement method (run from Python). Which of these differences affected the inference time is unverified.
