#!/usr/bin/env python3
"""COCO val2017 mAP of the int8 pipeline, run here or taken from board_eval.py output."""
import argparse
import base64
import io
import sys
import time

import numpy as np

from coco import coco_map, coco_pose_map, with_index


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('model', nargs='?', help='prefix of the model files, e.g. yolo26n_480')
    ap.add_argument('--data', required=True, help='directory written by prepare_data.py')
    ap.add_argument('--count', type=int, default=0, help='number of images (default: all)')
    ap.add_argument('--detections', help='output of board_eval.py (file, or - for stdin) instead of running the model')
    a = ap.parse_args()

    if a.detections:
        f = sys.stdin if a.detections == '-' else open(a.detections)
        rows, kpts = None, None
        for line in f:
            if line.startswith('TIMES'):
                print(line.strip())
            elif line.startswith('DETECTIONS'):
                d = np.load(io.BytesIO(base64.b64decode(line.split()[1])))
                rows, size, n = d['rows'], int(d['size']), int(d['count'])
                kpts = d['kpts'] if 'kpts' in d else None
        if rows is None:
            sys.exit('no DETECTIONS line in the input')
        name = 'board'
    else:
        from yolo26 import Detector
        det = Detector(a.model, edgetpu=False)
        size, name = det.size, a.model
        x = np.load(f'{a.data}/val{size}_uint8.npy', mmap_mode='r')
        n = a.count or len(x)
        rows, kp, start = [], [], time.perf_counter()
        for i in range(n):
            rows.append(with_index(i, det.detect(np.asarray(x[i]), conf=0.001)))
            kp.append(det.keypoints)
        print(f'{(time.perf_counter() - start) / n * 1000:.1f} ms per image')
        rows = np.concatenate(rows)
        kpts = np.concatenate(kp) if det.nk else None
    if kpts is not None:
        bm, bm50, km, km50 = coco_pose_map(rows, kpts, a.data, size, n)
        print(f'{name}: person box mAP50-95 {bm:.2f} mAP50 {bm50:.2f}, '
              f'keypoints mAP50-95 {km:.2f} mAP50 {km50:.2f} ({n} images)')
        return
    m, m50 = coco_map(rows, a.data, size, n)
    print(f'{name}: mAP50-95 {m:.2f} mAP50 {m50:.2f} ({n} images)')


if __name__ == '__main__':
    main()
