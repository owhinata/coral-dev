#!/usr/bin/env python3
"""Convert timm's MobileNetV4 Conv-S to a fully int8-quantized TFLite model for the Edge TPU.

Steps:
  1. Fold the input normalisation into the first convolution, so the model takes raw
     RGB pixels (uint8) like the Coral models do.
  2. Equalise the channels of the residual streams (see equalize_streams).
  3. Export: PyTorch -> ONNX -> SavedModel (onnx2tf) -> full-integer TFLite.

With --weights, a checkpoint fine-tuned by qat.py is converted instead (step 3 only).
"""
import argparse
import os
import shutil
import subprocess
import sys

import numpy as np
import timm
import torch

MODEL = 'mobilenetv4_conv_small.e2400_r224_in1k'


def fold_input_norm(m):
    """Make the model take pixels scaled to 0..1 instead of mean/std-normalised input.

    conv((x - mean) / std) = conv'(x) - c, with conv' = conv / std and the constant c moved
    into the BatchNorm that follows. Zero padding now pads with black instead of the mean
    colour, so the outermost pixels of the first layer see a slightly different border.
    """
    mean = torch.tensor(m.pretrained_cfg['mean']).view(1, 3, 1, 1)
    std = torch.tensor(m.pretrained_cfg['std']).view(1, 3, 1, 1)
    with torch.no_grad():
        w = m.conv_stem.weight
        m.bn1.running_mean.add_((w * mean / std).sum(dim=(1, 2, 3)))
        w.div_(std)


def first_conv(block):
    """The convolution that reads a block's input."""
    if hasattr(block, 'pw_exp'):
        has_start = not isinstance(block.dw_start, torch.nn.Identity)
        return block.dw_start.conv if has_start else block.pw_exp.conv
    return block.conv


def equalize_streams(m, x, alpha):
    """Rescale the channels of the two residual streams so that they span similar ranges.

    A residual stream is written by the projection layer of every block in a stage and read by
    the first layer of the following blocks. A few of its channels are far larger than the
    rest, and TFLite gives the whole tensor one 8-bit scale, so the small channels lose their
    resolution. Dividing channel c of every writer by s[c] and multiplying the matching input
    weights of every reader by s[c] leaves the float function unchanged (no activation sits
    between them), while the quantized tensor now resolves every channel.

    s[c] = (range of channel c / typical range) ** alpha; alpha = 0 changes nothing and
    alpha = 1 makes all ranges equal. Ranges are the largest magnitudes seen on x.
    """
    for stage, after in ((2, m.blocks[3][0]), (3, m.blocks[4][0])):
        blocks = list(m.blocks[stage])
        peak = []
        hooks = [b.register_forward_hook(lambda _m, _i, o: peak.append(o.abs().amax(dim=(0, 2, 3)))) for b in blocks]
        with torch.no_grad():
            for k in range(0, len(x), 100):
                m(x[k:k + 100])
        for h in hooks:
            h.remove()
        r = torch.stack(peak).amax(0).clamp_min(1e-12)
        s = (r / torch.exp(torch.log(r).mean())) ** alpha
        with torch.no_grad():
            for b in blocks:                                  # writers
                b.pw_proj.bn.weight.div_(s)
                b.pw_proj.bn.bias.div_(s)
            for b in blocks[1:] + [after]:                    # readers
                conv = first_conv(b)
                conv.weight.mul_(s.view(-1, 1, 1, 1) if conv.groups > 1 else s.view(1, -1, 1, 1))
        print(f'stage {stage}: channel range max/median {float(r.max() / r.median()):.1f} -> '
              f'{float((r / s).max() / (r / s).median()):.1f}')


def to_tflite(m, calib, work, out):
    """PyTorch -> ONNX -> SavedModel -> full-integer TFLite with uint8 input and output."""
    import tensorflow as tf
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    torch.onnx.export(m, torch.zeros(1, 3, 224, 224), f'{work}/model.onnx', opset_version=17,
                      input_names=['input'], output_names=['logits'], dynamo=False)
    # The TensorFlow Lite converter backend: onnx2tf's own flatbuffer writer fails on this model.
    r = subprocess.run([os.path.join(os.path.dirname(sys.executable), 'onnx2tf'), '-i', f'{work}/model.onnx',
                        '-o', f'{work}/saved_model', '-tb', 'tf_converter', '-n'], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stdout[-3000:] + r.stderr[-3000:])
    conv = tf.lite.TFLiteConverter.from_saved_model(f'{work}/saved_model')
    conv.optimizations = [tf.lite.Optimize.DEFAULT]
    conv.representative_dataset = lambda: ([(c[None] / 255).astype(np.float32)] for c in calib)
    conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    conv.inference_input_type = tf.uint8
    conv.inference_output_type = tf.uint8
    with open(out, 'wb') as f:
        f.write(conv.convert())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--calib', required=True, help='calib_uint8.npy from prepare_data.py')
    ap.add_argument('--out', required=True, help='output .tflite')
    ap.add_argument('--work', default='', help='directory for intermediate files (default: <out>.work)')
    ap.add_argument('--alpha', type=float, default=0.5, help='equalisation strength, 0 disables it (default: 0.5)')
    ap.add_argument('--weights', default='', help='checkpoint from qat.py to convert instead of the pretrained model')
    ap.add_argument('--num-calib', type=int, default=500, help='calibration images for the converter (default: 500)')
    a = ap.parse_args()

    calib = np.load(a.calib)
    calib = calib[np.random.default_rng(0).permutation(len(calib))]
    if a.weights:
        # Already folded, equalised and fine-tuned: only the fake quantizers are switched off.
        from qat import empty_net
        m = empty_net()
        m.load_state_dict(torch.load(a.weights, map_location='cpu'))
        m.eval()
        m.quant(False)
    else:
        m = timm.create_model(MODEL, pretrained=True).eval()
        fold_input_norm(m)
        if a.alpha > 0:
            equalize_streams(m, torch.from_numpy(calib).permute(0, 3, 1, 2).float() / 255, a.alpha)
    to_tflite(m, calib[:a.num_calib], a.work or a.out + '.work', a.out)
    print('wrote', a.out)


if __name__ == '__main__':
    main()
