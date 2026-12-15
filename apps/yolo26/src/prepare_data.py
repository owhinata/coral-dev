#!/usr/bin/env python3
"""COCO parquet shards -> letterboxed uint8 arrays for calibration and evaluation.

Writes to OUT (SIZE is the model input size):
  val<SIZE>_uint8.npy    all validation images, (N, SIZE, SIZE, 3)
  val<SIZE>_meta.npy     per image: image_id, scale, pad x, pad y, width, height
  board<SIZE>_uint8.npy  the first --board validation images, for the accuracy test on the board
  calib<SIZE>_uint8.npy  --calib training images, for the quantization ranges
"""
import argparse
import io

import numpy as np
import pyarrow.parquet as pq
from PIL import Image

from yolo26 import letterbox


def images(path):
    for batch in pq.ParquetFile(path).iter_batches(batch_size=128, columns=['image', 'image_id']):
        for image, image_id in zip(batch.column('image').to_pylist(), batch.column('image_id').to_pylist()):
            yield Image.open(io.BytesIO(image['bytes'])), image_id


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--val', nargs='+', required=True, help='validation shards (.parquet)')
    ap.add_argument('--train', required=True, help='one training shard (.parquet)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--size', type=int, default=320)
    ap.add_argument('--calib', type=int, default=400)
    ap.add_argument('--board', type=int, default=500)
    a = ap.parse_args()
    s = a.size

    calib = np.zeros((a.calib, s, s, 3), np.uint8)
    for i, (im, _) in zip(range(a.calib), images(a.train)):
        calib[i] = letterbox(im, s)[0]
    np.save(f'{a.out}/calib{s}_uint8.npy', calib)

    n = sum(pq.ParquetFile(p).metadata.num_rows for p in a.val)
    val = np.lib.format.open_memmap(f'{a.out}/val{s}_uint8.npy', 'w+', np.uint8, (n, s, s, 3))
    meta = np.zeros((n, 6))
    i = 0
    for path in a.val:
        for im, image_id in images(path):
            val[i], r, px, py = letterbox(im, s)
            meta[i] = image_id, r, px, py, im.size[0], im.size[1]
            i += 1
    val.flush()
    np.save(f'{a.out}/val{s}_meta.npy', meta)
    np.save(f'{a.out}/board{s}_uint8.npy', val[:a.board])
    print(f'{n} validation images, {a.calib} calibration images, {s}x{s}')


if __name__ == '__main__':
    main()
