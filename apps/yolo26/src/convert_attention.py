#!/usr/bin/env python3
"""The two attentions of YOLO26n -> float TFLite models for LiteRT on the CPU.

Reads <prefix>.json from convert.py and writes <prefix>_s10.tflite and <prefix>_s22.tflite. Each
model takes the uint8 qkv and pev that one Edge TPU segment outputs and gives the uint8 input s of
the next segment: the dequantizing, the attention in float32 (per head, softmax(q k^T / sqrt(d)) v,
plus the positional term pev; model.QSplit.mix is the same in PyTorch) and the quantizing all run
in one LiteRT call. The scales and zero points are fixed in the model, so it
belongs to the segments of the same <prefix>.json.
"""
import argparse
import json

import numpy as np
import tensorflow as tf


def build(qkv_key, pev_key, out_key, heads=2, key_dim=32):
    """TFLite flatbuffer for one attention; the keys are (shape, scale, zero point) from the JSON."""
    (qkv_shape, qkv_scale, qkv_zero), (pev_shape, pev_scale, pev_zero), (_, out_scale, out_zero) = \
        qkv_key, pev_key, out_key
    _, h, w, c = pev_shape

    @tf.function(input_signature=[tf.TensorSpec(qkv_shape, tf.uint8, 'qkv'),
                                  tf.TensorSpec(pev_shape, tf.uint8, 'pev')])
    def f(qkv, pev):
        qkv = (tf.cast(qkv, tf.float32) - qkv_zero) * np.float32(qkv_scale)
        pev = (tf.cast(pev, tf.float32) - pev_zero) * np.float32(pev_scale)
        t = tf.transpose(tf.reshape(qkv, [h * w, heads, -1]), [1, 0, 2])      # head, position, channel
        q, k, v = t[:, :, :key_dim], t[:, :, key_dim:2 * key_dim], t[:, :, 2 * key_dim:]
        x = tf.nn.softmax(tf.matmul(q * np.float32(key_dim ** -0.5), k, transpose_b=True))
        y = tf.reshape(tf.transpose(tf.matmul(x, v), [1, 0, 2]), [1, h, w, c]) + pev
        return tf.cast(tf.clip_by_value(tf.round(y / np.float32(out_scale) + out_zero), 0, 255), tf.uint8)

    m = tf.Module()
    m.f = f
    return tf.lite.TFLiteConverter.from_concrete_functions([f.get_concrete_function()], m).convert()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('prefix', help='output prefix given to convert.py, e.g. build/yolo26n_320')
    a = ap.parse_args()

    with open(a.prefix + '.json') as f:
        meta = json.load(f)

    def key(seg, name):
        s = meta[seg]
        return (s['inputs'] + s['outputs'])[(s['in_names'] + s['out_names']).index(name)]

    for n, src, dst in (('10', 'a', 'b'), ('22', 'b', 'c')):
        out = f'{a.prefix}_s{n}.tflite'
        with open(out, 'wb') as f:
            f.write(build(key(src, 'qkv' + n), key(src, 'pev' + n), key(dst, 's' + n)))
        print('wrote', out)


if __name__ == '__main__':
    main()
