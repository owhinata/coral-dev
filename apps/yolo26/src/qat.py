#!/usr/bin/env python3
"""Quantization-aware fine-tuning of the split YOLO26n by distillation from the float model.

The student is model.QSplit with simulated int8 quantization, the teacher the original float
model; the student learns to reproduce the teacher's raw head outputs, so no labels are needed.
The result is a float checkpoint for `convert.py --qat`.

--data holds calib<size>_uint8.npy, val<size>_uint8.npy, val<size>_meta.npy (prepare_data.py) and
annotations/instances_val2017.json; the validation images are only used to report the mAP.
"""
import argparse
import glob
import math
import os
import time

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

import model
from coco import coco_map, with_index
from yolo26 import decode, letterbox


class Images(torch.utils.data.Dataset):
    """Half letterboxed whole images (what the model sees when deployed), half random crops; random flip."""

    def __init__(self, files, size):
        self.files, self.size = files, size

    def __len__(self):
        return len(self.files)

    def __getitem__(self, i):
        im = Image.open(self.files[i]).convert('RGB')
        s = self.size
        w, h = im.size
        if np.random.rand() < 0.5:
            a = letterbox(im, s)[0]
        else:
            for _ in range(10):
                area = w * h * np.random.uniform(0.25, 1)
                ratio = math.exp(np.random.uniform(math.log(3 / 4), math.log(4 / 3)))
                cw, ch = int(round(math.sqrt(area * ratio))), int(round(math.sqrt(area / ratio)))
                if cw <= w and ch <= h:
                    break
            else:
                cw = ch = min(w, h)
            left, top = np.random.randint(0, w - cw + 1), np.random.randint(0, h - ch + 1)
            a = np.asarray(im.resize((s, s), Image.BILINEAR, box=(left, top, left + cw, top + ch)))
        if np.random.rand() < 0.5:
            a = a[:, ::-1]
        return torch.from_numpy(np.ascontiguousarray(a)).permute(2, 0, 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--images', required=True, help='directory of training .jpg files (fetch_coco.py)')
    ap.add_argument('--data', required=True)
    ap.add_argument('--weights', default='yolo26n.pt', help='Ultralytics weights (downloaded if missing)')
    ap.add_argument('--out', default='qat.pt')
    ap.add_argument('--size', type=int, default=480)
    ap.add_argument('--epochs', type=float, default=3)
    ap.add_argument('--lr', type=float, default=5e-5)
    ap.add_argument('--batch', type=int, default=64)
    ap.add_argument('--cls-weight', type=float, default=50.0)
    ap.add_argument('--box-weight', type=float, default=2.0)
    ap.add_argument('--val', type=int, default=500, help='validation images for the progress reports')
    ap.add_argument('--every', type=int, default=500, help='steps between progress reports')
    ap.add_argument('--workers', type=int, default=min(24, os.cpu_count()))
    a = ap.parse_args()
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.manual_seed(0)
    np.random.seed(0)
    size = a.size

    teacher = model.Raw(a.weights).eval().to(dev)
    net = model.QSplit(a.weights).to(dev)
    calib = torch.from_numpy(np.load(f'{a.data}/calib{size}_uint8.npy')[:200]).permute(0, 3, 1, 2)
    val = np.load(f'{a.data}/val{size}_uint8.npy', mmap_mode='r')

    def score(m, quantized):
        """mAP50-95 of m on the first --val validation images."""
        m.eval()
        rows = []
        for i in range(a.val):
            with torch.no_grad():
                b, s = m(torch.from_numpy(np.array(val[i])).to(dev).permute(2, 0, 1)[None].float() / 255)
            p = s[0].sigmoid().cpu().numpy().T
            if quantized:       # the int8 model returns the probabilities in 1/256 steps
                p = np.clip(np.round(p * 256), 0, 255) / 256
            rows.append(with_index(i, decode(b[0].cpu().numpy().T, p, size, conf=0.001)))
        return coco_map(np.concatenate(rows), a.data, size, a.val)[0]

    net.quant(False)
    print(f'teacher mAP {score(teacher, False):.2f}, student as float {score(net, False):.2f} ({a.val} images)',
          flush=True)
    net.calibrate(calib, dev)
    print(f'simulated int8 before training: mAP {score(net, True):.2f}', flush=True)

    files = sorted(glob.glob(f'{a.images}/*.jpg'))
    loader = torch.utils.data.DataLoader(Images(files, size), batch_size=a.batch, shuffle=True,
                                         num_workers=a.workers, drop_last=True, persistent_workers=True)
    opt = torch.optim.Adam(net.parameters(), lr=a.lr)
    total = int(a.epochs * len(loader))
    step, best, start = 0, 0.0, time.time()
    print(f'{len(files)} training images, {total} steps on {dev}', flush=True)
    while step < total:
        for batch in loader:
            if step >= total:
                break
            for g in opt.param_groups:
                g['lr'] = a.lr * 0.5 * (1 + math.cos(math.pi * step / total))
            x = batch.to(dev).float() / 255
            with torch.no_grad():
                tb, ts = teacher(x)
                tp = ts.sigmoid()
            net.train()
            sb, ss = net(x)
            w = tp.amax(1, keepdim=True)        # how much of an object the teacher sees at each cell
            cls = F.binary_cross_entropy_with_logits(ss, tp, reduction='none').sum(1).mean()
            box = (w * (sb - tb).abs()).sum() / (w.sum() + 1) + 0.02 * (sb - tb).abs().mean()
            loss = a.cls_weight * cls + a.box_weight * box
            opt.zero_grad()
            loss.backward()
            opt.step()
            step += 1
            if step % 50 == 0:
                rate = step * a.batch / (time.time() - start)
                print(f'step {step}/{total} loss {loss.item():.4f} cls {cls.item():.4f} box {box.item():.4f} '
                      f'{rate:.0f} img/s', flush=True)
            if step % a.every == 0 or step == total:
                m = score(net, True)
                print(f'step {step}: simulated int8 mAP {m:.2f}', flush=True)
                if m >= best:
                    best = m
                    torch.save(net.state_dict(), a.out)
    print(f'best {best:.2f}, saved to {a.out}')


if __name__ == '__main__':
    main()
