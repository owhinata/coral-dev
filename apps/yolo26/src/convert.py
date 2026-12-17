#!/usr/bin/env python3
"""YOLO26n -> three int8 TFLite models (segments A, B, C of model.py) for the Edge TPU.

Writes <out>_a.tflite, <out>_b.tflite, <out>_c.tflite and <out>.json. The JSON lists, for every
input and output of every segment, its name and its (shape, scale, zero point); yolo26.py uses
that to find the tensors again after the Edge TPU compiler has reordered them.
"""
import argparse
import json
import os
import tempfile

import numpy as np
import torch

import model
import onnx_tf


def to_tflite(mod, example, in_names, out_names, samples, out):
    """One segment: PyTorch -> ONNX -> TensorFlow (NHWC) -> full-integer TFLite."""
    import onnx
    import onnxsim
    import tensorflow as tf
    from ai_edge_litert.interpreter import Interpreter

    def nhwc(t):
        return np.ascontiguousarray(t.numpy().transpose(0, 2, 3, 1))

    with torch.no_grad():
        torch_out = mod(*example)
    with tempfile.TemporaryDirectory() as work:
        path = f'{work}/model.onnx'
        torch.onnx.export(mod, example, path, opset_version=17, input_names=in_names, output_names=out_names,
                          dynamo=False)
        simplified, ok = onnxsim.simplify(onnx.load(path))
        assert ok
        onnx.save(simplified, path)
        fn, names, shapes = onnx_tf.build(path)
    assert names == in_names
    err = max(float(np.abs(o.numpy() - nhwc(t)).max()) for o, t in zip(fn(*[nhwc(e) for e in example]), torch_out))
    print(f'  TensorFlow vs PyTorch: max abs difference {err:.1e}', flush=True)
    assert err < 1e-3

    tfm = tf.Module()
    tfm.f = tf.function(lambda *x: {f'output_{i}': o for i, o in enumerate(fn(*x))},
                        input_signature=[tf.TensorSpec(s, tf.float32, n) for n, s in zip(names, shapes)])
    conv = tf.lite.TFLiteConverter.from_concrete_functions([tfm.f.get_concrete_function()], tfm)
    conv.optimizations = [tf.lite.Optimize.DEFAULT]
    conv.representative_dataset = lambda: ({k: nhwc(t[k]) for k in in_names} for t in samples)
    conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    conv.inference_input_type = tf.uint8
    conv.inference_output_type = tf.uint8
    # One scale per weight tensor. With the default (one scale per output channel), Edge TPU
    # Compiler 14.1 produced models that computed wrong values on the Edge TPU; 16.0 compiles
    # them correctly (docs/en/development/yolo26.md#per-tensor), but qat.py trains for this scale.
    conv._experimental_disable_per_channel = True
    with open(out, 'wb') as f:
        f.write(conv.convert())

    it = Interpreter(model_path=out)
    sig = list(it._get_full_signature_list().values())[0]

    def key(details, index):
        d = [d for d in details if d['index'] == index][0]
        return [[int(v) for v in d['shape']], float(d['quantization'][0]), int(d['quantization'][1])]

    meta = dict(in_names=in_names, out_names=out_names,
                inputs=[key(it.get_input_details(), sig['inputs'][k]) for k in in_names],
                outputs=[key(it.get_output_details(), sig['outputs'][f'output_{i}']) for i in range(len(out_names))])
    for k in ('inputs', 'outputs'):
        assert len({json.dumps(v) for v in meta[k]}) == len(meta[k]), 'two tensors with the same shape and scale'
    return meta


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--weights', default='yolo26n.pt', help='Ultralytics weights (downloaded if missing)')
    ap.add_argument('--qat', help='checkpoint from qat.py (optional)')
    ap.add_argument('--calib', required=True, help='calib<size>_uint8.npy from prepare_data.py')
    ap.add_argument('--samples', type=int, default=300, help='number of calibration images')
    ap.add_argument('--out', required=True, help='output prefix, e.g. build/yolo26n_320')
    a = ap.parse_args()

    net = model.QSplit(a.weights, sigmoid=True)
    if a.qat:
        net.load_state_dict(torch.load(a.qat, map_location='cpu'))
    net.quant(False)        # export the float function; the converter does the quantizing
    net.eval()

    calib = np.load(a.calib)[:a.samples]
    size = calib.shape[1]
    samples = []
    for c in calib:
        x = torch.from_numpy(c).permute(2, 0, 1)[None].float() / 255
        t = net.tensors(x)      # the inputs of B and C are tensors the model itself produces
        t['images'] = x
        samples.append(t)

    meta = dict(size=size)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    for name, mod, ins, outs in (('a', net.A, ['images'], model.A_OUT), ('b', net.B, model.B_IN, model.B_OUT),
                                 ('c', net.C, model.C_IN, model.C_OUT)):
        print(f'segment {name}', flush=True)
        meta[name] = to_tflite(mod, tuple(samples[0][k] for k in ins), ins, outs, samples, f'{a.out}_{name}.tflite')
    with open(a.out + '.json', 'w') as f:
        json.dump(meta, f, indent=1)


if __name__ == '__main__':
    main()
