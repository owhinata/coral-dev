#!/usr/bin/env python3
"""Turn ImageNetV2 (10 images per class) into calibration and evaluation arrays.

  calib_uint8.npy            2 images per class, used to calibrate the quantization
  eval_uint8.npy / _labels   the other 8 images per class, used to measure accuracy
  board_uint8.npy / _labels  every 4th evaluation image, small enough to copy to the board

Images are resized to 256 on the shorter side and centre-cropped to 224 (RGB, uint8, NHWC).
"""
import argparse
import glob
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image


def load(path):
    im = Image.open(path).convert('RGB')
    w, h = im.size
    s = 256 / min(w, h)
    im = im.resize((max(224, round(w * s)), max(224, round(h * s))), Image.BICUBIC)
    w, h = im.size
    left, top = (w - 224) // 2, (h - 224) // 2
    return np.asarray(im.crop((left, top, left + 224, top + 224)), dtype=np.uint8)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src', help='extracted imagenetv2-matched-frequency-format-val directory')
    ap.add_argument('out', help='output directory')
    a = ap.parse_args()
    calib, evals, labels = [], [], []
    for c in range(1000):
        files = sorted(glob.glob(f'{a.src}/{c}/*'))
        calib += files[:2]
        evals += files[2:]
        labels += [c] * len(files[2:])
    with ProcessPoolExecutor() as ex:
        np.save(f'{a.out}/calib_uint8.npy', np.stack(list(ex.map(load, calib, chunksize=64))))
        x = np.stack(list(ex.map(load, evals, chunksize=64)))
    y = np.array(labels)
    np.save(f'{a.out}/eval_uint8.npy', x)
    np.save(f'{a.out}/eval_labels.npy', y)
    np.save(f'{a.out}/board_uint8.npy', x[::4])
    np.save(f'{a.out}/board_labels.npy', y[::4])
    print(f'calibration {len(calib)} images, evaluation {len(evals)} images')


if __name__ == '__main__':
    main()
