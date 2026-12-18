"""YOLO26n rebuilt from conv-only segments around its two attentions, with optional simulated int8.

The convs are written so that they translate to convs only (onnx_tf.py), and the model is cut
around the two attention blocks (layers 10 and 22):

    A: image                  -> f4, f6, a10, b10, qkv10, pev10
       s10 = attention(qkv10, pev10)
    B: f4, f6, a10, b10, s10  -> box8, cls8, box16, cls16, cc22, bn22, qkv22, pev22
       s22 = attention(qkv22, pev22)
    C: cc22, bn22, s22        -> box32, cls32

box*/cls* are the outputs of the one-to-one (NMS-free) head for the strides 8, 16 and 32. The pose
model (yolo26n-pose.pt, one class: person) has the same layers up to the head, and its head adds
the keypoints for every stride: kxy* (x and y of the 17 keypoints, as offsets from the cell in
cells) and kv* (the probability that each keypoint is visible). They follow cls* in B and C.
convert.py joins the segments and the attentions (written in TensorFlow) into one model that runs
entirely on the Edge TPU; for that, A and B give q, k and v from convs of their own (tpu_parts).

With quantization off the segments and the attentions compute exactly what the original model
computes. With it on, the forward pass applies what the TFLite converter does to the convs:
symmetric int8 weights with one scale per output channel, one 8-bit min/max range per activation
tensor, 1/256 steps after a sigmoid. qat.py trains through that (the attentions stay float there,
while the Edge TPU model computes them in int8 too); convert.py exports the model.
"""
import os

os.environ.setdefault('YOLO_AUTOINSTALL', 'false')                       # no pip installs behind our back
os.environ.setdefault('YOLO_CONFIG_DIR', os.path.join(os.getcwd(), 'ultralytics'))   # settings stay in the work dir

import torch  # noqa: E402
import torch.nn as nn  # noqa: E402
import torch.nn.functional as F  # noqa: E402

A_OUT = ['f4', 'f6', 'a10', 'b10', 'qkv10', 'pev10']
B_IN = ['f4', 'f6', 'a10', 'b10', 's10']
C_IN = ['cc22', 'bn22', 's22']
STRIDES = (8, 16, 32)


class Raw(nn.Module):
    """The original model, returning the raw one-to-one head: boxes (B, 4, N), class logits (B, nc, N)
    and, for the pose model, keypoints (B, 51, N): x, y and visibility logit of each keypoint."""

    def __init__(self, weights='yolo26n.pt'):
        super().__init__()
        from ultralytics import YOLO
        self.m = YOLO(weights).model.eval()
        det = self.m.model[-1]
        det.end2end = True
        self.m.fuse()                       # BatchNorm into the convs
        head = det.one2one if det.one2one_cv2 is not None else det.one2many

        def forward(x):
            p = det.forward_head(x, **head)
            return (p['boxes'], p['scores']) + ((p['kpts'],) if 'kpts' in p else ())
        det.forward = forward

    def forward(self, x):
        return self.m(x)


def ste(x, q):
    """q in the forward pass, the gradient of x in the backward pass."""
    return x + (q - x).detach()


class ActQ(nn.Module):
    """8-bit quantization of an activation tensor over a learned-by-observation [lo, hi] range."""

    def __init__(self):
        super().__init__()
        self.enabled = False
        self.observe = 'ema'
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
        s = ((self.hi - self.lo) / 255).clamp_min(1e-8)
        z = torch.round(-self.lo / s)
        return ste(x, (torch.clamp(torch.round(x / s) + z, 0, 255) - z) * s)


class QC(nn.Module):
    """Conv2d (+ SiLU) as TFLite sees it: CONV_2D -> [LOGISTIC -> MUL], every tensor quantized."""

    def __init__(self, conv, act):
        super().__init__()
        self.conv, self.act, self.enabled = conv, act, False
        self.pre = ActQ()
        self.out = ActQ() if act else None

    def forward(self, x):
        c = self.conv
        w = c.weight
        if self.enabled:
            s = (w.detach().abs().amax(dim=(1, 2, 3), keepdim=True) / 127).clamp_min(1e-12)
            w = ste(w, torch.clamp(torch.round(w / s), -127, 127) * s)
        y = self.pre(F.conv2d(x, w, c.bias, c.stride, c.padding, c.dilation, c.groups))
        if not self.act:
            return y
        g = torch.sigmoid(y)
        if self.enabled:
            g = ste(g, torch.clamp(torch.round(g * 256), 0, 255) / 256)
        return self.out(y * g)


def part(qc, idx):
    """The output channels idx of a QC as a QC of its own.

    The original model slices tensors (chunk / split), which becomes STRIDED_SLICE in TFLite.
    Computing the wanted channels with a separate conv keeps the graph to convs only.
    """
    c = qc.conv
    n = nn.Conv2d(c.in_channels, len(idx), c.kernel_size, c.stride, c.padding, c.dilation, c.groups, bias=True)
    n.weight.data = c.weight.data[idx].clone()
    n.bias.data = c.bias.data[idx].clone()
    return QC(n, qc.act)


def wrap(mod):
    """Replace every fused ultralytics Conv and every bare Conv2d below mod by a QC."""
    from ultralytics.nn.modules.conv import Conv
    for name, ch in list(mod.named_children()):
        if isinstance(ch, Conv):
            assert isinstance(ch.act, (nn.SiLU, nn.Identity)) and ch.conv.bias is not None
            setattr(mod, name, QC(ch.conv, isinstance(ch.act, nn.SiLU)))
        elif isinstance(ch, nn.Conv2d):
            setattr(mod, name, QC(ch, False))
        elif not isinstance(ch, QC):
            wrap(ch)


class Seg(nn.Module):
    """One segment as a module of its own (for ONNX export)."""

    def __init__(self, root, name):
        super().__init__()
        self.root, self.name = root, name

    def forward(self, *x):
        return getattr(self.root, self.name)(*x)


class QSplit(nn.Module):
    """sigmoid=True puts the class sigmoid into the segments (for export); False returns logits (for training)."""

    def __init__(self, weights='yolo26n.pt', sigmoid=False):
        super().__init__()
        self.L = L = Raw(weights).m.model
        self.sigmoid = sigmoid
        det = L[-1]
        self.box, self.cls = (det.one2one_cv2, det.one2one_cv3) if det.one2one_cv2 is not None else (det.cv2, det.cv3)
        self.nc = det.nc
        self.pose = hasattr(det, 'kpt_shape')
        self.heads = ['box', 'cls'] + (['kxy', 'kv'] if self.pose else [])
        self.B_OUT = [f'{h}{s}' for s in STRIDES[:2] for h in self.heads] + ['cc22', 'bn22', 'qkv22', 'pev22']
        self.C_OUT = [f'{h}32' for h in self.heads]
        self.OUT = [f'{h}{s}' for s in STRIDES for h in self.heads]
        if self.pose:
            self.nk = det.kpt_shape[0]
            self.kfeat = det.one2one_cv4 if det.end2end else det.cv4
            kp = det.one2one_cv4_kpts if det.end2end else det.cv4_kpts
        wrap(L)
        self.aq = nn.ModuleDict()       # quantizers of add / concat outputs, created on first use
        self.ex = nn.ModuleDict()       # convs that replace tensor slices
        self.at = {}
        for i in (2, 4, 6, 8, 13, 16, 19, 22, 10):
            c = L[i].c
            r = list(range(2 * c))
            self.ex[f'lo{i}'], self.ex[f'hi{i}'] = part(L[i].cv1, r[:c]), part(L[i].cv1, r[c:])
        for i, a in ((10, L[10].m[0].attn), (22, L[22].m[0][1].attn)):
            kd, hd, nh = a.key_dim, a.head_dim, a.num_heads
            per = 2 * kd + hd
            self.at[i] = (nh, kd, hd, a.scale)
            self.ex[f'v{i}'] = part(a.qkv, [h * per + 2 * kd + j for h in range(nh) for j in range(hd)])
        if self.pose:
            # x, y, v interleaved per keypoint -> x and y in one conv, the visibility in another
            for j in range(len(STRIDES)):
                self.ex[f'kxy{j}'] = part(kp[j], [k * 3 + c for k in range(self.nk) for c in (0, 1)])
                self.ex[f'kv{j}'] = part(kp[j], [k * 3 + 2 for k in range(self.nk)])
        self.requires_grad_(True)
        self.eval()
        with torch.no_grad():
            self.tensors(torch.zeros(1, 3, 64, 64))      # creates the quantizers in self.aq

    A = property(lambda self: Seg(self, 'fa_tpu'))      # the segments of the Edge TPU model
    B = property(lambda self: Seg(self, 'fb_tpu'))
    C = property(lambda self: Seg(self, 'fc'))

    # --- building blocks ---
    def q(self, key, x):
        key = key.replace('.', '_')
        if key not in self.aq:
            self.aq[key] = ActQ().to(x.device)
        return self.aq[key](x)

    def bott(self, b, x, key):
        y = b.cv2(b.cv1(x))
        return self.q(key + '.add', x + y) if b.add else y

    def c3k(self, m, x, key):
        a = m.cv1(x)
        for j, b in enumerate(m.m):
            a = self.bott(b, a, f'{key}.b{j}')
        return m.cv3(self.q(key + '.cat', torch.cat((a, m.cv2(x)), 1)))

    def c3k2(self, i, x):
        blk = self.L[i]
        y = [self.ex[f'lo{i}'](x), self.ex[f'hi{i}'](x)]
        for j, m in enumerate(blk.m):
            key = f'l{i}.m{j}'
            y.append(self.c3k(m, y[-1], key) if type(m).__name__ == 'C3k' else self.bott(m, y[-1], key))
        return blk.cv2(self.q(f'l{i}.cat', torch.cat(y, 1)))

    def sppf(self, m, x):
        y = [m.cv1(x)]
        for _ in range(getattr(m, 'n', 3)):
            y.append(m.m(y[-1]))
        o = m.cv2(self.q('sppf.cat', torch.cat(y, 1)))
        return self.q('sppf.add', o + x) if getattr(m, 'add', False) else o

    def psa(self, blk, x, s, key):
        x = self.q(key + '.a', x + blk.attn.proj(self.q(key + '.s', s)))
        return self.q(key + '.b', x + blk.ffn(x))

    def score(self, x):
        if not self.sigmoid:
            return x
        g = torch.sigmoid(x)
        return ste(g, torch.clamp(torch.round(g * 256), 0, 255) / 256) if self.aq['sppf_cat'].enabled else g

    def head(self, j, x):
        """The head outputs of stride STRIDES[j] from its feature map: box, cls (+ kxy, kv)."""
        o = [self.box[j](x), self.score(self.cls[j](x))]
        if self.pose:
            f = self.kfeat[j](x)
            o += [self.ex[f'kxy{j}'](f), self.score(self.ex[f'kv{j}'](f))]
        return o

    def mix(self, i, qkv, pev):
        """The attention itself (convert.py writes the same in TensorFlow).

        With quantization on, the tensors that the Edge TPU model holds in int8 are quantized too:
        q (with the scale), k, v, the logits q k^T, the softmax (1/256 steps) and its product with v.
        """
        nh, kd, hd, scale = self.at[i]
        B, _, H, W = qkv.shape
        q, k, v = qkv.view(B, nh, 2 * kd + hd, H * W).split([kd, kd, hd], dim=2)
        key = f'at{i}'
        q, k, v = self.q(key + '.q', q * scale), self.q(key + '.k', k), self.q(key + '.v', v)
        attn = self.q(key + '.logit', q.transpose(-2, -1) @ k).softmax(dim=-1)
        if self.aq['sppf_cat'].enabled:
            attn = ste(attn, torch.clamp(torch.round(attn * 256), 0, 255) / 256)
        return self.q(key + '.y', v @ attn.transpose(-2, -1)).reshape(B, -1, H, W) + pev

    # --- the three segments ---
    def fa(self, x):
        L = self.L
        y = {}
        for i in range(10):
            x = self.c3k2(i, x) if i in (2, 4, 6, 8) else self.sppf(L[i], x) if i == 9 else L[i](x)
            y[i] = x
        a, b = self.ex['lo10'](x), self.ex['hi10'](x)
        at = L[10].m[0].attn
        return y[4], y[6], a, b, at.qkv(b), at.pe(self.ex['v10'](b))

    def fb(self, f4, f6, a, b, s10):
        L = self.L
        b = self.psa(L[10].m[0], b, s10, 'psa10')
        x = L[10].cv2(self.q('l10.cat', torch.cat((a, b), 1)))
        y = {4: f4, 6: f6, 10: x}
        for i in range(11, 22):
            m = L[i]
            t = type(m).__name__
            if t == 'Concat':
                x = self.q(f'cat{i}', torch.cat([x, y[m.f[1]]], 1))
            elif t == 'C3k2':
                x = self.c3k2(i, x)
            else:
                x = m(x)
            y[i] = x
        lo, hi = self.ex['lo22'](x), self.ex['hi22'](x)
        bn = self.bott(L[22].m[0][0], hi, 'l22.m0')
        at = L[22].m[0][1].attn
        return tuple(self.head(0, y[16]) + self.head(1, y[19])) + (
            self.q('l22.cc', torch.cat((lo, hi), 1)), bn, at.qkv(bn), at.pe(self.ex['v22'](bn)))

    def fc(self, cc, bn, s22):
        L = self.L
        p = self.psa(L[22].m[0][1], bn, s22, 'psa22')
        x = L[22].cv2(self.q('l22.cat', torch.cat((cc, p), 1)))
        return tuple(self.head(2, x))

    # --- the segments for the Edge TPU model (convert.py) ---
    def tpu_parts(self):
        """q, k and v of both attentions as convs of their own, cut from the (possibly trained) qkv conv.

        Slicing qkv would add STRIDED_SLICE; separate convs keep the graph to convs. q carries the
        attention's scale 1/sqrt(key_dim). Call after loading the weights.
        """
        L = self.L
        for i, a in ((10, L[10].m[0].attn), (22, L[22].m[0][1].attn)):
            nh, kd, hd, scale = self.at[i]
            per = 2 * kd + hd
            q = part(a.qkv, [h * per + j for h in range(nh) for j in range(kd)])
            q.conv.weight.data *= scale
            q.conv.bias.data *= scale
            self.ex[f'q{i}'] = q
            self.ex[f'k{i}'] = part(a.qkv, [h * per + kd + j for h in range(nh) for j in range(kd)])
            self.ex[f'w{i}'] = part(a.qkv, [h * per + 2 * kd + j for h in range(nh) for j in range(hd)])

    def qkv(self, i, x):
        return self.ex[f'q{i}'](x), self.ex[f'k{i}'](x), self.ex[f'w{i}'](x)

    def fa_tpu(self, x):
        """A with q10, k10, v10 in place of qkv10: f4, f6, a10, b10, q10, k10, v10, pev10."""
        f4, f6, a, b, _, pev = self.fa(x)
        return (f4, f6, a, b) + self.qkv(10, b) + (pev,)

    def fb_tpu(self, f4, f6, a, b, s10):
        """B with q22, k22, v22 in place of qkv22: box8 ... cc22, bn22, q22, k22, v22, pev22."""
        o = self.fb(f4, f6, a, b, s10)
        n = 2 * len(self.heads)         # head outputs of strides 8 and 16
        return o[:n + 2] + self.qkv(22, o[n + 1]) + (o[n + 3],)

    def all(self, img):
        """Every tensor that crosses a segment boundary, by name."""
        t = dict(zip(A_OUT, self.fa(img)))
        t['s10'] = self.mix(10, t['qkv10'], t['pev10'])
        t.update(zip(self.B_OUT, self.fb(*[t[k] for k in B_IN])))
        t['s22'] = self.mix(22, t['qkv22'], t['pev22'])
        t.update(zip(self.C_OUT, self.fc(*[t[k] for k in C_IN])))
        return t

    def tensors(self, img):
        with torch.no_grad():
            return self.all(img)

    def forward(self, img):
        """-> boxes (B, 4, N), scores (B, nc, N), in the order of the original head."""
        t = self.all(img)
        B = img.shape[0]
        return (torch.cat([t[f'box{s}'].reshape(B, 4, -1) for s in STRIDES], 2),
                torch.cat([t[f'cls{s}'].reshape(B, self.nc, -1) for s in STRIDES], 2))

    # --- quantization control ---
    def quant(self, on):
        for m in self.modules():
            if isinstance(m, (ActQ, QC)):
                m.enabled = on

    def calibrate(self, x, dev):
        """Set every activation range to the min/max over the images x (uint8 NCHW tensor), then enable quantization."""
        self.train()
        self.quant(False)
        for m in self.modules():
            if isinstance(m, ActQ):
                m.observe = 'minmax'
                m.lo.zero_()
                m.hi.zero_()
        with torch.no_grad():
            for k in range(0, len(x), 50):
                self(x[k:k + 50].to(dev).float() / 255)
        for m in self.modules():
            if isinstance(m, ActQ):
                m.observe = 'ema'
        self.quant(True)
        self.eval()
