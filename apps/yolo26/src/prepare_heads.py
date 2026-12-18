#!/usr/bin/env python3
"""Open Images heads (fetch_heads.py) -> the arrays of prepare_data.py, for convert.py, evaluate.py and qat.py.

  <out>/val<size>_uint8.npy      the letterboxed images of --split (the first --count of them)
  <out>/val<size>_meta.npy       image id, scale, padding and original size
  <out>/board<size>_uint8.npy    the first 500 of them, for board_eval.py
  <out>/calib<size>_uint8.npy    400 random train images with heads
  <out>/annotations/instances_val2017.json   the ground truth (the name coco.py looks for)

Use the test split for the reported accuracy and the validation split for the progress reports of
qat.py, which keeps the checkpoint that scores best on them.
"""
import argparse
import json
import os
import random

import numpy as np
from PIL import Image

from yolo26 import letterbox


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('heads', help='dataset directory written by fetch_heads.py')
    ap.add_argument('out')
    ap.add_argument('--split', default='test', choices=['test', 'validation'])
    ap.add_argument('--count', type=int, default=0, help='use only the first COUNT images (0: all)')
    ap.add_argument('--size', type=int, default=480)
    a = ap.parse_args()
    s = a.size
    os.makedirs(f'{a.out}/annotations', exist_ok=True)

    with open(f'{a.heads}/heads_{a.split}.json') as f:
        gt = json.load(f)
    if a.count:
        gt['images'] = gt['images'][:a.count]
        keep = {d['id'] for d in gt['images']}
        gt['annotations'] = [x for x in gt['annotations'] if x['image_id'] in keep]
    with open(f'{a.out}/annotations/instances_val2017.json', 'w') as f:
        json.dump(gt, f)

    images = gt['images']
    val = np.lib.format.open_memmap(f'{a.out}/val{s}_uint8.npy', 'w+', np.uint8, (len(images), s, s, 3))
    meta = np.zeros((len(images), 6))
    for i, d in enumerate(images):
        im = Image.open(f"{a.heads}/images/{a.split}/{d['file_name']}").convert('RGB')
        val[i], r, px, py = letterbox(im, s)
        meta[i] = d['id'], r, px, py, im.size[0], im.size[1]
    val.flush()
    np.save(f'{a.out}/val{s}_meta.npy', meta)
    np.save(f'{a.out}/board{s}_uint8.npy', val[:500])

    names = sorted(os.listdir(f'{a.heads}/labels/train'))
    random.Random(0).shuffle(names)
    calib = np.zeros((min(400, len(names)), s, s, 3), np.uint8)
    for i, n in enumerate(names[:len(calib)]):
        calib[i] = letterbox(Image.open(f'{a.heads}/images/train/{n[:-4]}.jpg').convert('RGB'), s)[0]
    np.save(f'{a.out}/calib{s}_uint8.npy', calib)
    print(len(images), a.split, 'images,', len(calib), 'calibration images')


if __name__ == '__main__':
    main()
