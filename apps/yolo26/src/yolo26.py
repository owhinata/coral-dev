"""YOLO26n as three int8 TFLite segments with the attention computed on the CPU in between.

The segments run on the Edge TPU (or the CPU); the two attentions run as small float TFLite models
(convert_attention.py) on the CPU.

Runtime for the board and the PC. Needs only numpy, pillow and a TFLite interpreter
(PyCoral for the Edge TPU, ai-edge-litert for the CPU).
"""
import json
import os
import time

import numpy as np

STRIDES = (8, 16, 32)

LABELS = (
    'person', 'bicycle', 'car', 'motorcycle', 'airplane', 'bus', 'train', 'truck', 'boat', 'traffic light',
    'fire hydrant', 'stop sign', 'parking meter', 'bench', 'bird', 'cat', 'dog', 'horse', 'sheep', 'cow',
    'elephant', 'bear', 'zebra', 'giraffe', 'backpack', 'umbrella', 'handbag', 'tie', 'suitcase', 'frisbee',
    'skis', 'snowboard', 'sports ball', 'kite', 'baseball bat', 'baseball glove', 'skateboard', 'surfboard',
    'tennis racket', 'bottle', 'wine glass', 'cup', 'fork', 'knife', 'spoon', 'bowl', 'banana', 'apple',
    'sandwich', 'orange', 'broccoli', 'carrot', 'hot dog', 'pizza', 'donut', 'cake', 'chair', 'couch',
    'potted plant', 'bed', 'dining table', 'toilet', 'tv', 'laptop', 'mouse', 'remote', 'keyboard', 'cell phone',
    'microwave', 'oven', 'toaster', 'sink', 'refrigerator', 'book', 'clock', 'vase', 'scissors', 'teddy bear',
    'hair drier', 'toothbrush')


def letterbox(im, size):
    """PIL image -> uint8 (size, size, 3) padded with grey, plus the scale and padding to map boxes back."""
    from PIL import Image
    w, h = im.size
    r = min(size / w, size / h)
    nw, nh = round(w * r), round(h * r)
    px, py = (size - nw) // 2, (size - nh) // 2
    out = np.full((size, size, 3), 114, np.uint8)
    out[py:py + nh, px:px + nw] = np.asarray(im.convert('RGB').resize((nw, nh), Image.BILINEAR))
    return out, r, px, py


def anchors(size):
    """Cell centres (N, 2) in cells and the stride of each cell (N, 1), in the order of the head outputs."""
    pts, strides = [], []
    for s in STRIDES:
        n = size // s
        y, x = np.meshgrid(np.arange(n) + 0.5, np.arange(n) + 0.5, indexing='ij')
        pts.append(np.stack([x.ravel(), y.ravel()], 1))
        strides.append(np.full((n * n, 1), s))
    return np.concatenate(pts).astype(np.float32), np.concatenate(strides).astype(np.float32)


def decode(box, prob, size, conf=0.25, max_det=300):
    """Head outputs -> detections.

    box (N, 4): distances from the cell centre to the left, top, right and bottom edge, in cells.
    prob (N, 80): class probabilities.
    Returns (K, 6): x1 y1 x2 y2 score class in pixels of the model input, best first. The head is
    trained to give one box per object, so there is no NMS.
    """
    pts, strides = anchors(size)
    flat = prob.ravel()
    k = min(max_det, flat.size)
    idx = np.argpartition(-flat, k - 1)[:k]
    idx = idx[np.argsort(-flat[idx])]
    idx = idx[flat[idx] >= conf]
    ai, ci = idx // prob.shape[1], idx % prob.shape[1]
    return np.concatenate([(pts[ai] - box[ai, :2]) * strides[ai], (pts[ai] + box[ai, 2:]) * strides[ai],
                           flat[idx, None], ci[:, None].astype(np.float32)], 1)


def dequantize(t):
    """A quantized tensor (uint8 array, scale, zero point) -> float32 array."""
    q, scale, zero = t
    return (q.astype(np.float32) - zero) * np.float32(scale)


class Attention:
    """One attention as a float TFLite model on the CPU (convert_attention.py wrote it).

    Takes the quantized qkv and pev and returns the quantized input of the next segment, with the
    scale and zero point that segment expects.
    """

    def __init__(self, path, quantization):
        from ai_edge_litert.interpreter import Interpreter
        self.it = Interpreter(model_path=path, num_threads=os.cpu_count())
        self.it.allocate_tensors()
        sig = list(self.it._get_full_signature_list().values())[0]
        self.inputs = sig['inputs']                     # name -> tensor index
        self.output = list(sig['outputs'].values())[0]
        self.quantization = quantization

    def run(self, qkv, pev):
        self.it.set_tensor(self.inputs['qkv'], qkv[0][None])
        self.it.set_tensor(self.inputs['pev'], pev[0][None])
        self.it.invoke()
        return (self.it.get_tensor(self.output)[0], *self.quantization)


class Segment:
    """One TFLite model with named inputs and outputs.

    Tensors stay quantized between the segments: an output is a tuple (uint8 array, scale, zero
    point), and an input given as such a tuple is passed on as it is when the scales agree, or
    converted through a 256-entry table when they differ. Converting every tensor to float and
    back costs more time on the board than the Edge TPU needs for the inference itself.
    """

    def __init__(self, path, meta, edgetpu):
        if edgetpu:
            from pycoral.utils.edgetpu import make_interpreter
            self.it = make_interpreter(path)
        else:
            from ai_edge_litert.interpreter import Interpreter
            self.it = Interpreter(model_path=path, num_threads=os.cpu_count())
        self.it.allocate_tensors()
        ins, outs = self.it.get_input_details(), self.it.get_output_details()
        self.inputs = {n: self.find(ins, k) for n, k in zip(meta['in_names'], meta['inputs'])}
        self.outputs = {n: self.find(outs, k) for n, k in zip(meta['out_names'], meta['outputs'])}
        self.tables = {}

    @staticmethod
    def find(details, key):
        """The tensor with this shape, scale and zero point.

        The Edge TPU compiler reorders inputs and outputs and drops their names, so convert.py
        records these three values for every tensor and checks that they are unique.
        """
        shape, scale, zero = key
        m = [d for d in details if list(d['shape']) == shape and d['quantization'][1] == zero
             and abs(d['quantization'][0] - scale) < 1e-9 * max(1, scale)]
        assert len(m) == 1, (key, len(m))
        return m[0]

    def quantized(self, name, v):
        """v as the uint8 array input `name` expects. v: uint8 image, float array or quantized tensor."""
        scale, zero = self.inputs[name]['quantization']
        if not isinstance(v, tuple):
            if v.dtype == np.uint8:
                return v
            return np.clip(np.rint(v / scale) + zero, 0, 255).astype(np.uint8)
        q, s, z = v
        if z == zero and abs(s - scale) < 1e-5 * scale:
            return q
        if name not in self.tables:
            real = (np.arange(256, dtype=np.float64) - z) * s
            self.tables[name] = np.clip(np.rint(real / scale) + zero, 0, 255).astype(np.uint8)
        return self.tables[name][q]

    def run(self, **x):
        for name, v in x.items():
            self.it.set_tensor(self.inputs[name]['index'], self.quantized(name, v)[None])
        self.it.invoke()
        return {name: (self.it.get_tensor(d['index'])[0], *d['quantization']) for name, d in self.outputs.items()}


class Detector:
    """prefix names the files convert.py wrote: <prefix>.json and <prefix>_{a,b,c}[_edgetpu].tflite.

    The attentions run as <prefix>_s10.tflite and <prefix>_s22.tflite (convert_attention.py) on the
    CPU.
    """

    def __init__(self, prefix, edgetpu=True):
        with open(prefix + '.json') as f:
            meta = json.load(f)
        self.size = meta['size']
        suffix = '_edgetpu.tflite' if edgetpu else '.tflite'
        self.a, self.b, self.c = (Segment(f'{prefix}_{k}{suffix}', meta[k], edgetpu) for k in 'abc')
        self.s10, self.s22 = (Attention(f'{prefix}_{name}.tflite', seg.inputs[name]['quantization'])
                              for name, seg in (('s10', self.b), ('s22', self.c)))
        pts, strides = anchors(self.size)
        n = np.cumsum([0] + [(self.size // s) ** 2 for s in STRIDES])
        self.pts = {s: pts[n[i]:n[i + 1]] for i, s in enumerate(STRIDES)}
        self.times = {}

    def forward(self, image):
        """uint8 (size, size, 3) -> the head outputs box8, cls8, ... cls32 as quantized tensors."""
        t0 = time.perf_counter()
        a = self.a.run(images=image)
        t1 = time.perf_counter()
        s10 = self.s10.run(a['qkv10'], a['pev10'])
        t2 = time.perf_counter()
        b = self.b.run(f4=a['f4'], f6=a['f6'], a10=a['a10'], b10=a['b10'], s10=s10)
        t3 = time.perf_counter()
        s22 = self.s22.run(b['qkv22'], b['pev22'])
        t4 = time.perf_counter()
        c = self.c.run(cc22=b['cc22'], bn22=b['bn22'], s22=s22)
        t5 = time.perf_counter()
        self.times = dict(a=t1 - t0, attention=t2 - t1 + t4 - t3, b=t3 - t2, c=t5 - t4)
        return {**b, **c}

    def raw(self, image):
        """uint8 (size, size, 3) -> box (N, 4) and prob (N, 80) as float, see decode()."""
        o = self.forward(image)
        return (np.concatenate([dequantize(o[f'box{s}']).reshape(-1, 4) for s in STRIDES]),
                np.concatenate([dequantize(o[f'cls{s}']).reshape(-1, 80) for s in STRIDES]))

    def detect(self, image, conf=0.25, max_det=300):
        """uint8 (size, size, 3) -> (K, 6) x1 y1 x2 y2 score class, as decode() gives them.

        Works on the quantized outputs: the score threshold is applied to the uint8 values, and
        only the few cells that pass it are converted to float.
        """
        o = self.forward(image)
        t = time.perf_counter()
        rows = []
        for s in STRIDES:
            q, scale, zero = o[f'cls{s}']
            q = q.reshape(-1, q.shape[-1])
            n = q.shape[1]
            idx = np.flatnonzero(q.ravel() >= max(int(np.ceil(conf / scale + zero - 1e-6)), 0))
            ai, ci = idx // n, idx % n
            score = (q[ai, ci].astype(np.float32) - zero) * np.float32(scale)
            bq, bscale, bzero = o[f'box{s}']
            box = (bq.reshape(-1, 4)[ai].astype(np.float32) - bzero) * np.float32(bscale)
            pts = self.pts[s][ai]
            rows.append(np.concatenate([(pts - box[:, :2]) * s, (pts + box[:, 2:]) * s,
                                        score[:, None], ci[:, None].astype(np.float32)], 1))
        d = np.concatenate(rows)
        d = d[np.argsort(-d[:, 4], kind='stable')[:max_det]]
        self.times['decode'] = time.perf_counter() - t
        return d
