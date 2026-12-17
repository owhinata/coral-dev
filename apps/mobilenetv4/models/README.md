# Prebuilt MobileNetV4 Conv-S models

Built with this app from timm's `mobilenetv4_conv_small.e2400_r224_in1k`
(https://huggingface.co/timm/mobilenetv4_conv_small.e2400_r224_in1k, Apache-2.0,
revision `331fb803779522b685cf942e15f914fb6741c1eb`). The converted models are distributed
under the same license.

| File | Content |
|---|---|
| `mobilenetv4_conv_small_quant.tflite` | int8, residual streams equalised (`convert.py`) |
| `mobilenetv4_conv_small_quant_edgetpu.tflite` | the same, compiled for the Edge TPU |
| `mobilenetv4_conv_small_qat_quant.tflite` | int8, additionally fine-tuned with `qat.py` (2 epochs on COCO train2017) |
| `mobilenetv4_conv_small_qat_quant_edgetpu.tflite` | the same, compiled for the Edge TPU |
| `imagenet_labels_1000.txt` | the 1000 ImageNet class names (no `background` entry) |

Input: 224x224 RGB, uint8, raw pixel values. Output: 1000 classes, uint8.
Compiled with Edge TPU Compiler 16.0; all operations run on the Edge TPU.

`cmake --build build/mobilenetv4 --target deploy-prebuilt` copies them to the board without
running the conversion. Accuracy and speed are in `docs/en/development/mobilenetv4.md`.
