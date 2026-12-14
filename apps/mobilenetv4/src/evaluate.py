#!/usr/bin/env python3
"""Top-1 accuracy of a uint8-input TFLite classifier on the arrays from prepare_data.py.

Runs on the PC (CPU) with ai-edge-litert and on the board with PyCoral: a model whose name
ends in _edgetpu.tflite is run on the Edge TPU.
"""
import argparse

import numpy as np


def make_interpreter(path, threads):
    if path.endswith('_edgetpu.tflite'):
        from pycoral.utils.edgetpu import make_interpreter as make
        return make(path)
    from ai_edge_litert.interpreter import Interpreter
    return Interpreter(model_path=path, num_threads=threads)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('model')
    ap.add_argument('--images', required=True, help='*_uint8.npy')
    ap.add_argument('--labels', required=True, help='*_labels.npy')
    ap.add_argument('--offset', type=int, default=0,
                    help='index of the first real class (1 for models with a background class)')
    ap.add_argument('--threads', type=int, default=4)
    a = ap.parse_args()
    x, y = np.load(a.images, mmap_mode='r'), np.load(a.labels)
    it = make_interpreter(a.model, a.threads)
    it.allocate_tensors()
    i, o = it.get_input_details()[0], it.get_output_details()[0]
    ok = 0
    for im, label in zip(x, y):
        it.set_tensor(i['index'], np.asarray(im)[None])
        it.invoke()
        ok += int(it.get_tensor(o['index'])[0].argmax() - a.offset == label)
    print(f'{a.model}: top-1 {ok / len(y) * 100:.2f}% ({len(y)} images)')


if __name__ == '__main__':
    main()
