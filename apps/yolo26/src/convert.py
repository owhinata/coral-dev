#!/usr/bin/env python3
"""YOLO26n -> one int8 TFLite model that runs entirely on the Edge TPU.

The conv-only segments A, B and C of model.py go through ONNX to TensorFlow (onnx_tf.py), the two
attentions in between are written in TensorFlow, and the whole is quantized as one model.

Writes <out>.tflite and <out>.json. The JSON lists the size and, for every output, its name and
(shape, scale, zero point); yolo26.py uses that to find the outputs again after the Edge TPU
compiler has reordered them and dropped their names.
"""
import argparse
import json
import os
import tempfile

import numpy as np
import torch

import model
import onnx_tf

A_OUT = ['f4', 'f6', 'a10', 'b10', 'q10', 'k10', 'v10', 'pev10']
B_OUT = ['box8', 'cls8', 'box16', 'cls16', 'cc22', 'bn22', 'q22', 'k22', 'v22', 'pev22']
OUT = ['box8', 'cls8', 'box16', 'cls16', 'box32', 'cls32']


def nhwc(t):
    return np.ascontiguousarray(t.numpy().transpose(0, 2, 3, 1))


def to_tf(mod, example, in_names):
    """One segment: PyTorch -> ONNX -> TensorFlow function over NHWC tensors."""
    import onnx
    import onnxsim

    with tempfile.TemporaryDirectory() as work, torch.no_grad():
        path = f'{work}/model.onnx'
        torch.onnx.export(mod, example, path, opset_version=17, input_names=in_names, dynamo=False)
        simplified, ok = onnxsim.simplify(onnx.load(path))
        assert ok
        onnx.save(simplified, path)
        fn, names, _ = onnx_tf.build(path)
    assert names == in_names
    return fn


def attention(tf, q, k, v, pev, heads):
    """softmax(q k^T) v per head, plus pev (model.QSplit.mix; the scale is already in q).

    Only RESHAPE, TRANSPOSE, BATCH_MATMUL and SOFTMAX, which Edge TPU Compiler 16.0 maps.
    """
    _, h, w, _ = q.shape

    def split(t):       # (1, h, w, heads * d) -> (heads, h * w, d)
        return tf.transpose(tf.reshape(t, [h * w, heads, -1]), [1, 0, 2])

    x = tf.nn.softmax(tf.matmul(split(q), split(k), transpose_b=True))
    y = tf.transpose(tf.matmul(x, split(v)), [1, 0, 2])
    return tf.reshape(y, [1, h, w, -1]) + pev


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--weights', default='yolo26n.pt', help='Ultralytics weights (downloaded if missing)')
    ap.add_argument('--qat', help='checkpoint from qat.py (optional)')
    ap.add_argument('--calib', required=True, help='calib<size>_uint8.npy from prepare_data.py')
    ap.add_argument('--samples', type=int, default=300, help='number of calibration images')
    ap.add_argument('--out', required=True, help='output prefix, e.g. build/yolo26n_320')
    a = ap.parse_args()

    import tensorflow as tf
    from ai_edge_litert.interpreter import Interpreter, OpResolverType

    net = model.QSplit(a.weights, sigmoid=True)
    if a.qat:
        net.load_state_dict(torch.load(a.qat, map_location='cpu'))
    net.tpu_parts()
    net.quant(False)        # export the float function; the converter does the quantizing
    net.eval()
    net.requires_grad_(False)

    calib = np.load(a.calib)[:a.samples]
    size = calib.shape[1]
    x = torch.from_numpy(calib[0]).permute(2, 0, 1)[None].float() / 255
    t = net.tensors(x)      # example inputs of B and C
    fa = to_tf(net.A, (x,), ['images'])
    fb = to_tf(net.B, tuple(t[k] for k in model.B_IN), model.B_IN)
    fc = to_tf(net.C, tuple(t[k] for k in model.C_IN), model.C_IN)
    heads10, heads22 = net.at[10][0], net.at[22][0]

    def forward(image):
        o = dict(zip(A_OUT, fa(image)))
        s10 = attention(tf, o['q10'], o['k10'], o['v10'], o['pev10'], heads10)
        o.update(zip(B_OUT, fb(o['f4'], o['f6'], o['a10'], o['b10'], s10)))
        s22 = attention(tf, o['q22'], o['k22'], o['v22'], o['pev22'], heads22)
        o['box32'], o['cls32'] = fc(o['cc22'], o['bn22'], s22)
        return [o[k] for k in OUT]

    err = max(float(np.abs(o.numpy() - nhwc(t[k])).max()) for o, k in zip(forward(nhwc(x)), OUT))
    print(f'TensorFlow vs PyTorch: max abs difference {err:.1e}', flush=True)
    assert err < 1e-3

    tfm = tf.Module()
    tfm.f = tf.function(lambda image: {k: o for k, o in zip(OUT, forward(image))},
                        input_signature=[tf.TensorSpec([1, size, size, 3], tf.float32, 'images')])
    conv = tf.lite.TFLiteConverter.from_concrete_functions([tfm.f.get_concrete_function()], tfm)
    conv.optimizations = [tf.lite.Optimize.DEFAULT]
    conv.representative_dataset = lambda: ([c[None].astype(np.float32) / 255] for c in calib)
    conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    conv.inference_input_type = tf.uint8
    conv.inference_output_type = tf.uint8
    # One scale per weight tensor. With the default (one scale per output channel), Edge TPU
    # Compiler 14.1 produced models that computed wrong values on the Edge TPU; 16.0 compiles
    # them correctly (docs/en/development/yolo26.md#per-tensor), but qat.py trains for this scale.
    conv._experimental_disable_per_channel = True
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out + '.tflite', 'wb') as f:
        f.write(conv.convert())

    it = Interpreter(model_path=a.out + '.tflite',
                     experimental_op_resolver_type=OpResolverType.BUILTIN_WITHOUT_DEFAULT_DELEGATES)
    sig = list(it._get_full_signature_list().values())[0]['outputs']
    details = {d['index']: d for d in it.get_output_details()}

    def key(d):
        return [[int(v) for v in d['shape']], float(d['quantization'][0]), int(d['quantization'][1])]

    meta = dict(size=size, out_names=OUT, outputs=[key(details[sig[k]]) for k in OUT])
    assert len({json.dumps(v) for v in meta['outputs']}) == len(OUT), 'two outputs with the same shape and scale'
    with open(a.out + '.json', 'w') as f:
        json.dump(meta, f, indent=1)
    print('wrote', a.out + '.tflite', flush=True)


if __name__ == '__main__':
    main()
