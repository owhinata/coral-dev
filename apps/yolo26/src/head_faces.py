"""Put a cartoon face over every head in the video.

The heads come from a YOLO26n trained on heads (train_head.sh; it has one class). The pipelines are
those of object_blurrer.py: the faces are painted into the very frame the heads were detected in,
before the video is encoded, so the faces underneath never leave the board.

The heads are followed from frame to frame (tracker.py), so everybody keeps the same face, and a head
that is missed for a few frames stays covered. A head the detector does not find is not covered.

usage, on the board with apps/edgetpuvision deployed:
  ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/head_faces.py \
      main_server | main  --model PREFIX [--face FILE.png ...] [--source ...] [options]
  main_server: stream to a browser (http://<board>:4664/)
  main: no display; --output FILE.mp4 writes the result, --print reports the rate
"""
import numpy as np
from PIL import Image

import faces
from object_blurrer import Blurrer, make_parser, run, serve
from tracker import ByteTracker

LOW = 0.1           # weakest detection that still extends a track
GROW = 2            # the tracker sees boxes this much larger: small heads move by more than their size


class Face:
    """An image with transparency, as Y, U, V and alpha planes in the sizes asked for."""

    def __init__(self, image, scale, center):
        """scale: side of the image per side of the head box; center: height of the head's centre in it."""
        self.scale, self.center = scale, center
        # Premultiplied by alpha, so that transparent pixels do not darken the edges when scaled
        a = np.asarray(image.convert('RGBa'), np.float32)
        alpha = a[..., 3:] / 255
        # BT.601, limited range
        m = np.array([[65.481, 128.553, 24.966], [-37.797, -74.203, 112.0], [112.0, -93.786, -18.214]]) / 255
        yuv = a[..., :3] @ m.T.astype(np.float32) + alpha * np.array([16, 128, 128], np.float32)
        self.yuva = [Image.fromarray(np.clip(c, 0, 255).astype(np.uint8))
                     for c in (yuv[..., 0], yuv[..., 1], yuv[..., 2], a[..., 3])]
        self.cache = {}

    @classmethod
    def load(cls, path):
        """A picture of one's own: what is not transparent in it covers the head box."""
        im = Image.open(path).convert('RGBA')
        box = im.getchannel('A').getbbox()
        if box is None:
            raise SystemExit('%s is completely transparent' % path)
        im = im.crop(box)
        im.thumbnail((faces.SIZE, faces.SIZE), Image.LANCZOS)
        out = Image.new('RGBA', (faces.SIZE, faces.SIZE), (0, 0, 0, 0))
        out.paste(im, ((faces.SIZE - im.width) // 2, (faces.SIZE - im.height) // 2))
        return cls(out, 1.0, 0.5)

    def planes(self, side):
        """[(colour, 256 - alpha) for Y, U, V], 16-bit, the colour times 256. side must be even."""
        p = self.cache.get(side)
        if p is None:
            def scaled(i, n):
                return np.asarray(self.yuva[i].resize((n, n), Image.BILINEAR)).astype(np.uint16)
            rest, rest2 = (256 - (scaled(3, n) * 257 >> 8) for n in (side, side // 2))
            p = [(scaled(0, side) << 8, rest), (scaled(1, side // 2) << 8, rest2), (scaled(2, side // 2) << 8, rest2)]
            if len(self.cache) >= 8:
                self.cache.pop(next(iter(self.cache)))
            self.cache[side] = p
        return p


def blend(plane, x, y, color, rest):
    """Put a premultiplied image on a plane at (x, y), clipped at its borders. rest: 256 - alpha."""
    h, w = color.shape
    x1, y1, x2, y2 = max(x, 0), max(y, 0), min(x + w, plane.shape[1]), min(y + h, plane.shape[0])
    if x2 > x1 and y2 > y1:
        r = plane[y1:y2, x1:x2]
        s = np.s_[y1 - y:y2 - y, x1 - x:x2 - x]
        r[:] = (r * rest[s] + color[s]) >> 8


class FaceReplacer(Blurrer):
    TITLE, DRAWING = 'head faces', 'faces'

    def __init__(self, args, *a, **k):
        # detections between LOW and the threshold only extend tracks
        self.tracker = ByteTracker(high=args.threshold, low=min(LOW, args.threshold))
        if args.face:
            self.faces = [Face.load(p) for p in args.face]
        else:
            self.faces = [Face(f(), 1 / faces.DISC, faces.CENTER) for f in faces.FACES]
        self.seen = 0
        super().__init__(args, *a, **k)

    def detection_threshold(self):
        return min(LOW, self.args.threshold)

    def plan(self, d):
        """[(face, side, x, y)], the nearest (largest) head last."""
        boxes = d.copy()
        center, half = (d[:, :2] + d[:, 2:4]) / 2, (d[:, 2:4] - d[:, :2]) / 2 * GROW
        boxes[:, :2], boxes[:, 2:4] = center - half, center + half
        self.tracker.update(boxes)
        s = self.layout.size.width / self.det.size
        x0, y0 = self.layout.window[0], self.layout.window[1]
        out = []
        for t in self.tracker.tracks:
            if t.missed > self.args.hold:
                continue
            if not hasattr(t, 'face'):
                t.face = self.faces[self.seen % len(self.faces)]
                self.seen += 1
            # The size is filtered, so that the face does not pulsate. The position is not: the filter
            # falls behind a head that speeds up or turns round.
            x1, y1, x2, y2 = t.predicted_box()
            side = max(x2 - x1, y2 - y1) / GROW * s * (1 + 2 * self.args.margin) * t.face.scale
            step = max(int(side / 64) * 2, 2)           # about 3 %: the scaled faces can be used again
            side = max(int(round(side / step)), 1) * step
            if side > 2 * max(self.frame_size):
                continue
            cx, cy = ((x1 + x2) / 2, (y1 + y2) / 2) if t.missed else t.center
            cx, cy = cx * s - x0, cy * s - y0
            out.append((t.face, side, int(cx - side / 2) // 2 * 2, int(cy - side * t.face.center) // 2 * 2))
        return sorted(out, key=lambda f: f[1])

    def paint(self, planes, plan):
        for face, side, x, y in plan:
            for i, (plane, (color, rest)) in enumerate(zip(planes, face.planes(side))):
                k = 2 if i else 1
                blend(plane, x // k, y // k, color, rest)


def parse_args():
    ap = make_parser()
    ap.description = 'Put a cartoon face over every head.'
    ap.add_argument('--face', nargs='+', metavar='FILE.png',
                    help='pictures (with transparency) to use instead of the built-in faces')
    ap.add_argument('--hold', type=int, default=5, help='frames a head stays covered after it was last detected')
    ap.set_defaults(threshold=0.25, margin=0.1, filter='all')
    return ap.parse_args()


def main():
    run(FaceReplacer, parse_args())


def main_server():
    serve(FaceReplacer, parse_args())
