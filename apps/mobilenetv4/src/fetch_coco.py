#!/usr/bin/env python3
"""Download COCO train2017 images (unlabelled training data for qat.py).

The images come from the parquet copy on Hugging Face (detection-datasets/coco, about 18 GB
for all 40 shards), which downloads far faster than the zip on cocodataset.org.
"""
import argparse
import json
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pyarrow.parquet as pq

REPO = 'https://huggingface.co/datasets/detection-datasets/coco'
API = 'https://huggingface.co/api/datasets/detection-datasets/coco/tree/main/data'


def fetch(args):
    path, out = args
    name = os.path.basename(path)
    done = f'{out}/.{name}.done'
    if os.path.exists(done):
        return 0
    tmp = f'{out}/.{name}'
    urllib.request.urlretrieve(f'{REPO}/resolve/main/{path}', tmp)
    n = 0
    for batch in pq.ParquetFile(tmp).iter_batches(batch_size=256, columns=['image', 'image_id']):
        for image, image_id in zip(batch.column('image').to_pylist(), batch.column('image_id').to_pylist()):
            with open(f'{out}/{image_id}.jpg', 'wb') as f:
                f.write(image['bytes'])
            n += 1
    os.remove(tmp)
    open(done, 'w').close()
    print(f'{name}: {n} images', flush=True)
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out', help='directory for the .jpg files')
    ap.add_argument('--shards', type=int, default=40, help='number of shards to fetch, about 2900 images each (default: all 40)')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tree = json.load(urllib.request.urlopen(API))
    shards = sorted(x['path'] for x in tree if '/train-' in x['path'])[:a.shards]
    with ThreadPoolExecutor(4) as ex:
        total = sum(ex.map(fetch, [(s, a.out) for s in shards]))
    print(f'{total} new images in {a.out}')


if __name__ == '__main__':
    main()
