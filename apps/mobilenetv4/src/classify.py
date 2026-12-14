#!/usr/bin/env python3
"""Classify an image with MobileNetV4 Conv-S on the board.

A model whose name ends in _edgetpu.tflite runs on the Edge TPU, any other on the CPU.
"""
import argparse
import time

import numpy as np
from PIL import Image


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model', required=True)
    ap.add_argument('--labels', required=True)
    ap.add_argument('--input', required=True, help='image file')
    ap.add_argument('--top_k', type=int, default=3)
    ap.add_argument('--count', type=int, default=5, help='number of inferences to time')
    a = ap.parse_args()
    if a.model.endswith('_edgetpu.tflite'):
        from pycoral.utils.edgetpu import make_interpreter
        it = make_interpreter(a.model)
    else:
        from ai_edge_litert.interpreter import Interpreter
        it = Interpreter(model_path=a.model, num_threads=4)
    it.allocate_tensors()
    i, o = it.get_input_details()[0], it.get_output_details()[0]
    labels = [line.strip() for line in open(a.labels)]

    # Same preprocessing as in training: 256 on the shorter side, centre crop 224.
    im = Image.open(a.input).convert('RGB')
    w, h = im.size
    s = 256 / min(w, h)
    im = im.resize((max(224, round(w * s)), max(224, round(h * s))), Image.BICUBIC)
    w, h = im.size
    left, top = (w - 224) // 2, (h - 224) // 2
    it.set_tensor(i['index'], np.asarray(im.crop((left, top, left + 224, top + 224)), dtype=np.uint8)[None])
    for _ in range(a.count):
        t = time.perf_counter()
        it.invoke()
        print(f'{(time.perf_counter() - t) * 1000:.2f} ms')
    scale, zero = o['quantization']
    logits = (it.get_tensor(o['index'])[0].astype(np.float32) - zero) * scale
    p = np.exp(logits - logits.max())
    p /= p.sum()
    for k in p.argsort()[::-1][:a.top_k]:
        print(f'{labels[k]}: {p[k]:.5f}')


if __name__ == '__main__':
    main()
