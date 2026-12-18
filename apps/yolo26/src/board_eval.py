#!/usr/bin/env python3
"""Run the detector over an array of images on the board and print the detections.

The board has no pycocotools, so the detections go to stdout (one base64 line) and the PC
computes the mAP:  scripts/run.sh '... board_eval.py ...' | evaluate.py --detections - --data DIR
"""
import argparse
import base64
import io
import time

import numpy as np

from coco import with_index
from yolo26 import Detector


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('model', help='prefix of the model files, e.g. yolo26n_480')
    ap.add_argument('images', help='board<size>_uint8.npy from prepare_data.py')
    ap.add_argument('--count', type=int, default=0, help='number of images (default: all)')
    ap.add_argument('--cpu', action='store_true', help='run the int8 models on the CPU')
    a = ap.parse_args()

    det = Detector(a.model, edgetpu=not a.cpu)
    x = np.load(a.images, mmap_mode='r')
    n = a.count or len(x)
    rows, kpts, times = [], [], {}
    for i in range(n):
        t = time.perf_counter()
        d = det.detect(np.asarray(x[i]), conf=0.001)
        times['total'] = times.get('total', 0) + time.perf_counter() - t
        for k, v in det.times.items():
            times[k] = times.get(k, 0) + v
        rows.append(with_index(i, d))
        kpts.append(det.keypoints)
    print('TIMES ' + ', '.join(f'{k} {v / n * 1000:.1f} ms' for k, v in times.items()))
    buf = io.BytesIO()
    extra = dict(kpts=np.concatenate(kpts)) if det.nk else {}
    np.savez_compressed(buf, rows=np.concatenate(rows), size=det.size, count=n, **extra)
    print('DETECTIONS ' + base64.b64encode(buf.getvalue()).decode())


if __name__ == '__main__':
    main()
