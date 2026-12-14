#!/usr/bin/env python3
"""Quantization-aware fine-tuning of MobileNetV4 Conv-S by distillation.

The student starts from the same model convert.py quantizes (input normalisation folded,
residual streams equalised), with BatchNorm folded into the convolutions. Its forward pass
applies the quantizers the TFLite converter applies later: per-channel symmetric int8 weights
and one 8-bit min/max range per activation tensor. It is trained to reproduce the outputs of
the original float model on unlabelled images, so no ImageNet labels are needed.

The result is a plain float checkpoint; `convert.py --weights` quantizes it post-training.
Needs a GPU. Runs on the training machine with only this directory, the arrays from
prepare_data.py and a folder of training images (fetch_coco.py).
"""
import argparse
import glob
import math
import os
import time

import numpy as np
import timm
import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image

import convert


def fold_bn(conv, bn):
    scale = bn.weight / torch.sqrt(bn.running_var + bn.eps)
    out = nn.Conv2d(conv.in_channels, conv.out_channels, conv.kernel_size, conv.stride, conv.padding,
                    conv.dilation, conv.groups, bias=True)
    out.weight.data = conv.weight.data * scale.view(-1, 1, 1, 1)
    out.bias.data = bn.bias.data - bn.running_mean * scale
    return out


def ste(x, q):
    """Use q in the forward pass and the gradient of x in the backward pass."""
    return x + (q - x).detach()


def quant_weight(w, per_channel=True):
    """Symmetric int8 (-127..127) fake quantization, per output channel or per tensor."""
    peak = w.detach().abs()
    peak = peak.amax(dim=tuple(range(1, w.dim())), keepdim=True) if per_channel else peak.amax()
    scale = (peak / 127).clamp_min(1e-12)
    return ste(w, torch.clamp(torch.round(w / scale), -127, 127) * scale)


class ActQuant(nn.Module):
    """Affine 8-bit fake quantization of one activation tensor.

    The range follows the min/max of the data, as the converter's calibration does: set from
    the calibration images first, then tracked with a moving average while training.
    """

    def __init__(self):
        super().__init__()
        self.enabled = True
        self.observe = 'ema'           # 'ema' while training, 'minmax' during calibration
        self.register_buffer('lo', torch.zeros(()))
        self.register_buffer('hi', torch.zeros(()))

    def forward(self, x):
        if self.training:
            lo, hi = x.detach().amin().clamp(max=0), x.detach().amax().clamp(min=0)
            if self.observe == 'minmax':
                self.lo.copy_(torch.minimum(self.lo, lo))
                self.hi.copy_(torch.maximum(self.hi, hi))
            else:
                self.lo.mul_(0.999).add_(lo * 0.001)
                self.hi.mul_(0.999).add_(hi * 0.001)
        if not self.enabled:
            return x
        scale = ((self.hi - self.lo) / 255).clamp_min(1e-8)
        zero = torch.round(-self.lo / scale)
        return ste(x, (torch.clamp(torch.round(x / scale) + zero, 0, 255) - zero) * scale)


class QConv(nn.Module):
    """Convolution (BatchNorm folded) + optional ReLU, as one quantized TFLite operator."""

    def __init__(self, conv, relu):
        super().__init__()
        self.conv, self.relu, self.act, self.enabled = conv, relu, ActQuant(), True

    def forward(self, x):
        c = self.conv
        y = F.conv2d(x, quant_weight(c.weight) if self.enabled else c.weight, c.bias,
                     c.stride, c.padding, c.dilation, c.groups)
        return self.act(F.relu(y) if self.relu else y)


class Block(nn.Module):
    def __init__(self, layers, skip):
        super().__init__()
        self.layers, self.skip, self.act = nn.Sequential(*layers), skip, ActQuant()

    def forward(self, x):
        y = self.layers(x)
        return self.act(x + y) if self.skip else y


class Net(nn.Module):
    """MobileNetV4 Conv-S with BatchNorm folded and a quantizer wherever TFLite has one."""

    def __init__(self, m):
        super().__init__()
        self.enabled = True
        self.input = ActQuant()
        layers = [QConv(fold_bn(m.conv_stem, m.bn1), True)]
        for stage in m.blocks:
            for b in stage:
                if not hasattr(b, 'pw_exp'):
                    layers.append(QConv(fold_bn(b.conv, b.bn1), True))
                    continue
                inner = []
                if not isinstance(b.dw_start, nn.Identity):
                    inner.append(QConv(fold_bn(b.dw_start.conv, b.dw_start.bn), False))
                inner.append(QConv(fold_bn(b.pw_exp.conv, b.pw_exp.bn), True))
                if not isinstance(b.dw_mid, nn.Identity):
                    inner.append(QConv(fold_bn(b.dw_mid.conv, b.dw_mid.bn), True))
                inner.append(QConv(fold_bn(b.pw_proj.conv, b.pw_proj.bn), False))
                layers.append(Block(inner, b.has_skip))
        self.features = nn.Sequential(*layers)
        self.pool = ActQuant()
        self.head = QConv(fold_bn(m.conv_head, m.norm_head), True)
        self.fc = m.classifier
        self.output = ActQuant()

    def forward(self, x):
        x = self.features(self.input(x))
        x = self.head(self.pool(x.mean((2, 3), keepdim=True))).flatten(1)
        w = quant_weight(self.fc.weight, per_channel=False) if self.enabled else self.fc.weight
        return self.output(F.linear(x, w, self.fc.bias))

    def quant(self, enabled):
        """Switch every fake quantizer on or off (off = the plain float model)."""
        for mod in self.modules():
            if isinstance(mod, (ActQuant, QConv, Net)):
                mod.enabled = enabled

    def calibrate(self, x, dev):
        """Set every activation range to the min/max over the images x (uint8 NCHW)."""
        self.train()
        self.quant(False)
        for mod in self.modules():
            if isinstance(mod, ActQuant):
                mod.observe = 'minmax'
                mod.lo.zero_()
                mod.hi.zero_()
        with torch.no_grad():
            for k in range(0, len(x), 100):
                self(x[k:k + 100].to(dev).float() / 255)
        for mod in self.modules():
            if isinstance(mod, ActQuant):
                mod.observe = 'ema'
        self.quant(True)


def student_base(calib, alpha):
    """The float model convert.py starts from: input normalisation folded, streams equalised."""
    m = timm.create_model(convert.MODEL, pretrained=True).eval()
    convert.fold_input_norm(m)
    if alpha > 0:
        convert.equalize_streams(m, torch.from_numpy(calib).permute(0, 3, 1, 2).float() / 255, alpha)
    return m


def empty_net():
    """A Net with the right structure, to load a checkpoint into."""
    return Net(timm.create_model(convert.MODEL, pretrained=False).eval())


class Images(torch.utils.data.Dataset):
    """Random-resized-crop + flip augmentation, returns uint8 CHW tensors."""

    def __init__(self, files):
        self.files = files

    def __len__(self):
        return len(self.files)

    def __getitem__(self, i):
        im = Image.open(self.files[i]).convert('RGB')
        w, h = im.size
        for _ in range(10):
            area = w * h * np.random.uniform(0.25, 1)
            ratio = math.exp(np.random.uniform(math.log(3 / 4), math.log(4 / 3)))
            cw, ch = int(round(math.sqrt(area * ratio))), int(round(math.sqrt(area / ratio)))
            if cw <= w and ch <= h:
                break
        else:
            cw = ch = min(w, h)
        left, top = np.random.randint(0, w - cw + 1), np.random.randint(0, h - ch + 1)
        im = im.resize((224, 224), Image.BICUBIC, box=(left, top, left + cw, top + ch))
        if np.random.rand() < 0.5:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        return torch.from_numpy(np.asarray(im, dtype=np.uint8).copy()).permute(2, 0, 1)


def accuracy(model, x, y, dev):
    """Top-1 (%) of a model that takes pixels scaled to 0..1."""
    model.eval()
    ok = 0
    with torch.no_grad():
        for k in range(0, len(y), 250):
            b = torch.from_numpy(np.asarray(x[k:k + 250])).to(dev).permute(0, 3, 1, 2).float() / 255
            ok += int((model(b).argmax(1).cpu() == torch.from_numpy(y[k:k + 250])).sum())
    return ok / len(y) * 100


class _Normalised(nn.Module):
    def __init__(self, m, mean, std):
        super().__init__()
        self.m, self.mean, self.std = m, mean, std

    def forward(self, x):
        return self.m((x - self.mean) / self.std)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--images', required=True, help='folder of training .jpg files (fetch_coco.py)')
    ap.add_argument('--data', required=True, help='folder with calib_uint8.npy, eval_uint8.npy, eval_labels.npy')
    ap.add_argument('--out', default='qat.pt', help='checkpoint to write (default: qat.pt)')
    ap.add_argument('--alpha', type=float, default=0.5, help='equalisation strength, as in convert.py (default: 0.5)')
    ap.add_argument('--epochs', type=float, default=2, help='passes over the training images (default: 2)')
    ap.add_argument('--lr', type=float, default=2e-5, help='peak learning rate, cosine decay (default: 2e-5)')
    ap.add_argument('--batch', type=int, default=128)
    ap.add_argument('--workers', type=int, default=min(24, os.cpu_count()))
    a = ap.parse_args()
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.manual_seed(0)
    np.random.seed(0)

    calib = np.load(f'{a.data}/calib_uint8.npy')
    ex, ey = np.load(f'{a.data}/eval_uint8.npy', mmap_mode='r'), np.load(f'{a.data}/eval_labels.npy')
    teacher = timm.create_model(convert.MODEL, pretrained=True).eval().to(dev)
    mean = torch.tensor(teacher.pretrained_cfg['mean'], device=dev).view(1, 3, 1, 1)
    std = torch.tensor(teacher.pretrained_cfg['std'], device=dev).view(1, 3, 1, 1)
    net = Net(student_base(calib, a.alpha)).to(dev)
    cal = torch.from_numpy(calib[::4]).permute(0, 3, 1, 2)

    teacher_acc = accuracy(_Normalised(teacher, mean, std), ex, ey, dev)
    net.quant(False)
    print(f'teacher (float) top-1 {teacher_acc:.2f}, student as float {accuracy(net, ex, ey, dev):.2f}', flush=True)
    net.calibrate(cal, dev)
    print(f'student with simulated quantization, before training: top-1 {accuracy(net, ex, ey, dev):.2f}', flush=True)

    files = sorted(glob.glob(f'{a.images}/*.jpg'))
    loader = torch.utils.data.DataLoader(Images(files), batch_size=a.batch, shuffle=True, num_workers=a.workers,
                                         drop_last=True, persistent_workers=True)
    opt = torch.optim.Adam(net.parameters(), lr=a.lr)
    total, step, best, start = int(a.epochs * len(loader)), 0, 0.0, time.time()
    print(f'{len(files)} training images, {total} steps on {dev}', flush=True)
    while step < total:
        for batch in loader:
            if step >= total:
                break
            for group in opt.param_groups:
                group['lr'] = a.lr * 0.5 * (1 + math.cos(math.pi * step / total))
            x = batch.to(dev).float() / 255
            with torch.no_grad():
                target = F.softmax(teacher((x - mean) / std), 1)
            net.train()
            loss = F.kl_div(F.log_softmax(net(x), 1), target, reduction='batchmean')
            opt.zero_grad()
            loss.backward()
            opt.step()
            step += 1
            if step % 100 == 0:
                print(f'step {step}/{total} loss {loss.item():.4f} {step * a.batch / (time.time() - start):.0f} img/s',
                      flush=True)
            if step % 400 == 0 or step == total:
                acc = accuracy(net, ex, ey, dev)
                print(f'step {step}: top-1 with simulated quantization {acc:.2f}', flush=True)
                if acc >= best:
                    best = acc
                    torch.save(net.state_dict(), a.out)
    print(f'best {best:.2f}, saved to {a.out}')


if __name__ == '__main__':
    main()
