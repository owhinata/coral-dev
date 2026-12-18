#!/usr/bin/env python3
"""Detect objects in an image with YOLO26n on the Edge TPU (or on the CPU with --cpu).

With the pose model (--model yolo26n-pose_480), people are found with their 17 keypoints.
"""
import argparse
import time

import numpy as np
from PIL import Image, ImageDraw

from yolo26 import LABELS, SKELETON, Detector, letterbox


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--model', required=True, help='prefix of the model files, e.g. yolo26n_480')
    ap.add_argument('--input', required=True, help='image file')
    ap.add_argument('--output', help='write the image with the boxes (and keypoints) drawn to this file')
    ap.add_argument('--conf', type=float, default=0.25, help='score threshold')
    ap.add_argument('--count', type=int, default=5, help='number of inferences to time')
    ap.add_argument('--cpu', action='store_true', help='run the int8 models on the CPU')
    a = ap.parse_args()

    det = Detector(a.model, edgetpu=not a.cpu)
    im = Image.open(a.input).convert('RGB')
    x, r, px, py = letterbox(im, det.size)
    for _ in range(a.count):
        t = time.perf_counter()
        d = det.detect(x, a.conf)
        total = (time.perf_counter() - t) * 1000
        print(f'{total:.1f} ms  (' + ', '.join(f'{k} {v * 1000:.1f}' for k, v in det.times.items()) + ')')

    w, h = im.size
    d[:, [0, 2]] = np.clip((d[:, [0, 2]] - px) / r, 0, w)       # back to the original image
    d[:, [1, 3]] = np.clip((d[:, [1, 3]] - py) / r, 0, h)
    kp = det.keypoints.copy()
    kp[..., 0], kp[..., 1] = (kp[..., 0] - px) / r, (kp[..., 1] - py) / r
    draw = ImageDraw.Draw(im)
    for j, (x1, y1, x2, y2, score, cls) in enumerate(d):
        name = LABELS[int(cls)]
        line = f'{name}: {score:.2f} [{x1:.0f}, {y1:.0f}, {x2:.0f}, {y2:.0f}]'
        draw.rectangle([x1, y1, x2, y2], outline=(255, 0, 0), width=2)
        draw.text((x1 + 3, y1 + 2), f'{name} {score:.2f}', fill=(255, 0, 0))
        if det.nk:
            k = kp[j]
            seen = k[:, 2] >= 0.5
            line += f', {int(seen.sum())} of {det.nk} keypoints visible'
            for k1, k2 in SKELETON:
                if seen[k1] and seen[k2]:
                    draw.line([tuple(k[k1, :2]), tuple(k[k2, :2])], fill=(0, 255, 0), width=2)
            for x, y in k[seen, :2]:
                draw.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(255, 255, 0))
        print(line)
    if not len(d):
        print('no detections')
    if a.output:
        im.save(a.output)


if __name__ == '__main__':
    main()
