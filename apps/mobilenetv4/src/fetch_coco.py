#!/usr/bin/env python3
"""Download COCO train2017 images (unlabelled training data for qat.py).

The images come from the parquet copy on Hugging Face (detection-datasets/coco, about 18 GB
for all 40 shards), which downloads far faster than the zip on cocodataset.org.
"""
import argparse
import json
import os
import shutil
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pyarrow.parquet as pq

REPO = 'https://huggingface.co/datasets/detection-datasets/coco'
API = 'https://huggingface.co/api/datasets/detection-datasets/coco/tree/main/data'


def download(url, dest, tries=10):
    """Download url to dest, resuming from the bytes already there when the connection drops."""
    for attempt in range(tries):
        have = os.path.getsize(dest) if os.path.exists(dest) else 0
        req = urllib.request.Request(url, headers={'Range': f'bytes={have}-'})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                if r.status != 206:      # server ignored the range: start over
                    have = 0
                total = have + int(r.headers['Content-Length'])
                with open(dest, 'ab' if have else 'wb') as f:
                    shutil.copyfileobj(r, f, 1 << 20)
        except urllib.error.HTTPError as e:
            if e.code == 416:            # nothing left to fetch
                return
            print(f'{os.path.basename(dest)}: {e}, retrying', flush=True)
            continue
        except OSError as e:
            print(f'{os.path.basename(dest)}: {e}, retrying', flush=True)
            continue
        if os.path.getsize(dest) >= total:
            return
        print(f'{os.path.basename(dest)}: connection closed early, resuming', flush=True)
    raise RuntimeError(f'could not download {url}')


def fetch(args):
    path, out = args
    name = os.path.basename(path)
    done = f'{out}/.{name}.done'
    if os.path.exists(done):
        return 0
    tmp = f'{out}/.{name}'
    download(f'{REPO}/resolve/main/{path}', tmp)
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
