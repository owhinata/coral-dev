"""Cartoon faces drawn with Pillow, to put over the heads found in a video.

    python faces.py sheet.png      # draws all of them on one sheet
"""
from PIL import Image, ImageDraw

SIZE = 320          # side of the square image a face is returned in
DISC = 0.78         # diameter of the head itself, as a fraction of SIZE (hair and ears go beyond it)
CENTER = 0.54       # height of its centre, as a fraction of SIZE
_S = 1000           # side of the drawing, scaled down for smooth edges
_INK = (60, 42, 40)


class _Pen:
    """Draws with coordinates relative to the centre of the head; its radius is 100."""

    def __init__(self):
        self.im = Image.new('RGBA', (_S, _S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.k = _S * DISC / 200

    def _p(self, x, y):
        return _S / 2 + x * self.k, _S * CENTER + y * self.k

    def _box(self, x, y, rx, ry):
        return [*self._p(x - rx, y - ry), *self._p(x + rx, y + ry)]

    def oval(self, x, y, rx, ry, fill, outline=_INK, width=4):
        self.d.ellipse(self._box(x, y, rx, ry), fill, outline, round(width * self.k) if outline else 0)

    def arc(self, x, y, rx, ry, a, b, fill=_INK, width=5):
        self.d.arc(self._box(x, y, rx, ry), a, b, fill, round(width * self.k))

    def part(self, x, y, rx, ry, a, b, fill):
        self.d.chord(self._box(x, y, rx, ry), a, b, fill)

    def poly(self, points, fill, width=4):
        pts = [self._p(*p) for p in points]
        self.d.polygon(pts, fill)
        self.d.line(pts + pts[:2], _INK, round(width * self.k), joint='curve')

    def block(self, x, y, rx, ry, r, fill, width=4):
        self.d.rounded_rectangle(self._box(x, y, rx, ry), r * self.k, fill, _INK, round(width * self.k))

    def eyes(self, dx=36, y=2, rx=9, ry=13):
        for x in (-dx, dx):
            self.oval(x, y, rx, ry, _INK, None)
            self.oval(x + 3, y - 5, rx / 3, ry / 3, (255, 255, 255), None)

    def cheeks(self, color, dx=58, y=30):
        for x in (-dx, dx):
            self.oval(x, y, 15, 10, color, None)

    def done(self):
        return self.im.resize((SIZE, SIZE), Image.LANCZOS)


def short_hair():
    p = _Pen()
    skin, hair = (255, 219, 184), (112, 72, 48)
    for x in (-98, 98):
        p.oval(x, 12, 16, 20, skin)
    p.oval(0, 0, 100, 100, skin)
    p.part(0, -4, 103, 103, 194, 346, hair)
    p.poly([(-99, -32), (-70, -8), (-48, -36), (-20, -10), (6, -38), (34, -10), (56, -36), (76, -10), (99, -32)], hair, 1)
    p.eyes(y=16)
    p.cheeks((255, 168, 150), y=44)
    p.part(0, 44, 26, 26, 0, 180, (190, 62, 62))
    return p.done()


def twin_buns():
    p = _Pen()
    skin, hair = (240, 190, 148), (48, 40, 66)
    for x in (-74, 74):
        p.oval(x, -84, 34, 34, hair)
    p.oval(0, 0, 100, 100, skin)
    p.part(0, -4, 103, 103, 200, 340, hair)
    p.arc(-36, 18, 15, 13, 190, 350, width=7)
    p.arc(36, 18, 15, 13, 190, 350, width=7)
    p.cheeks((240, 130, 120), y=40)
    p.arc(0, 38, 22, 18, 20, 160, width=6)
    return p.done()


def glasses():
    p = _Pen()
    skin, hair = (198, 140, 100), (236, 190, 80)
    for x, y in ((-88, -42), (-58, -78), (-18, -96), (26, -94), (64, -72), (90, -38)):
        p.oval(x, y, 33, 31, hair)
    p.oval(0, 4, 98, 96, skin)
    for x, y in ((-60, -62), (-22, -74), (20, -74), (58, -62)):
        p.oval(x, y, 28, 24, hair, None)
    p.eyes(y=10, rx=8, ry=11)
    for x in (-38, 38):
        p.oval(x, 10, 29, 27, None, (40, 90, 150), 6)
    p.arc(0, 12, 11, 8, 190, 350, (40, 90, 150), 6)
    p.arc(0, 44, 28, 18, 15, 165, width=6)
    return p.done()


def cat():
    p = _Pen()
    fur = (250, 190, 104)
    for s in (-1, 1):
        p.poly([(s * 92, -28), (s * 84, -122), (s * 22, -90)], fur)
        p.poly([(s * 78, -56), (s * 74, -98), (s * 44, -82)], (255, 204, 196), 1)
    p.oval(0, 0, 100, 100, fur)
    for x in (-22, 0, 22):
        p.oval(x, -76, 5, 16, (206, 130, 56), None)
    p.eyes(y=2, rx=11, ry=16)
    p.oval(0, 28, 9, 6, (222, 104, 110), None)
    p.arc(-11, 34, 11, 11, 10, 170)
    p.arc(11, 34, 11, 11, 10, 170)
    for s in (-1, 1):
        for y0, y1 in ((26, 16), (36, 38), (46, 60)):
            p.d.line([p._p(s * 46, y0), p._p(s * 90, y1)], _INK, round(3 * p.k))
    return p.done()


def bear():
    p = _Pen()
    fur, light = (160, 108, 76), (238, 212, 180)
    for x in (-72, 72):
        p.oval(x, -76, 33, 33, fur)
        p.oval(x, -76, 17, 17, light, None)
    p.oval(0, 0, 100, 100, fur)
    p.oval(0, 38, 42, 33, light, None)
    p.eyes(y=-6)
    p.oval(0, 24, 15, 10, _INK, None)
    p.arc(0, 34, 17, 18, 20, 160)
    return p.done()


def robot():
    p = _Pen()
    p.d.line([p._p(0, -92), p._p(0, -116)], _INK, round(6 * p.k))
    p.oval(0, -120, 12, 12, (240, 92, 84))
    for x in (-100, 100):
        p.block(x, 6, 14, 28, 6, (120, 140, 160))
    p.block(0, 2, 98, 94, 34, (172, 200, 216))
    p.block(0, -8, 74, 36, 18, (40, 58, 78))
    for x in (-36, 36):
        p.oval(x, -8, 17, 17, (112, 236, 220), None)
    p.block(0, 58, 42, 15, 6, (250, 250, 250))
    for x in (-21, 0, 21):
        p.d.line([p._p(x, 45), p._p(x, 71)], _INK, round(3 * p.k))
    return p.done()


FACES = (short_hair, cat, twin_buns, robot, glasses, bear)


if __name__ == '__main__':
    import sys
    sheet = Image.new('RGB', (3 * SIZE, 2 * SIZE), (150, 200, 160))
    for i, f in enumerate(FACES):
        im = f()
        sheet.paste(im, (i % 3 * SIZE, i // 3 * SIZE), im)
    sheet.save(sys.argv[1])
