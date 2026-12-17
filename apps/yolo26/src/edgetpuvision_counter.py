"""Object counting with YOLO26n in edgetpuvision, like Ultralytics' ObjectCounter with a line.

Every frame is detected with YOLO26n (yolo26.py), the detections are tracked (tracker.py) and a
track is counted once when its centre crosses the counting line (counter.py): IN when it moves
down across a line wider than tall, or right across a taller one; OUT the other way. The overlay
shows the line, the tracked boxes with their ids and recent paths, and the counts.

usage, on the board with apps/edgetpuvision deployed:
  ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/edgetpuvision_counter.py \
      main | main_server  --model PREFIX [--line X1,Y1,X2,Y2] [--filter person,car] [options]
  main: HDMI display, main_server: browser (http://<board>:4664/)
  --line: the counting line in fractions of the camera image (default: a vertical line
          down the middle, 0.5,0,0.5,1)
"""
import collections
import time

from edgetpuvision import svg, utils
from edgetpuvision.apps import run_app, run_server
from edgetpuvision.detect import CSS_STYLES, make_get_color, size_em

from counter import LineCounter
from tracker import ByteTracker
from yolo26 import LABELS, Detector

TRAIL = 30      # frames of path drawn behind each track


def to_input(layout, u, v):
    """A point in fractions of the camera image -> pixels of the model input."""
    x0, y0, w, h = layout.window
    sw, sh = layout.size
    iw, ih = layout.inference_size
    return (x0 + u * w) * iw / sw, (y0 + v * h) * ih / sh


def overlay(layout, title, line, tracks, trails, counter, labels, get_color, inference_time, inference_rate):
    x0, y0, width, height = layout.window
    iw, ih = layout.inference_size
    sx, sy = layout.size[0] / iw, layout.size[1] / ih     # model input -> overlay coordinates
    font_size = 0.03 * height
    doc = svg.Svg(width=width, height=height, viewBox='%s %s %s %s' % layout.window,
                  font_size=font_size, font_family='monospace', font_weight=500)
    defs = svg.Defs()
    defs += CSS_STYLES
    doc += defs

    (ax, ay), (bx, by) = line
    doc += svg.Line(x1=ax * sx, y1=ay * sy, x2=bx * sx, y2=by * sy,
                    style='stroke:yellow;stroke-width:0.25em')
    for t in tracks:
        color = get_color(t.cls)
        pts = trails.get(t.id, ())
        if len(pts) > 1:
            doc += svg.Path(d='M ' + ' L '.join('%.1f %.1f' % (x * sx, y * sy) for x, y in pts),
                            style='stroke:%s;stroke-width:0.15em;fill:none' % color)
        x1, y1, x2, y2 = t.box
        x, y, w, h = x1 * sx, y1 * sy, (x2 - x1) * sx, (y2 - y1) * sy
        # No '#': the browser client loads the SVG as an unescaped data: URL, where '#' ends it.
        caption = 'id:%d %s' % (t.id, labels.get(t.cls, t.cls))
        doc += svg.Rect(x=x, y=y, width=w, height=h, style='stroke:%s' % color, _class='bbox')
        doc += svg.Rect(x=x, y=y + h, width=size_em(len(caption)), height='1.2em', fill=color)
        text = svg.Text(x=x, y=y + h, fill='black')
        text += svg.TSpan(caption, dy='1em')
        doc += text

    ox = x0 + 20
    lines = [title, 'IN %d  OUT %d' % (counter.total['IN'], counter.total['OUT'])]
    lines += ['  %s: IN %d  OUT %d' % (labels.get(c, c), n['IN'], n['OUT'])
              for c, n in sorted(counter.per_class.items())]
    lines.append('Tracks: %d  Inference: %.1f ms (%.1f fps)' % (len(tracks), inference_time * 1000,
                                                              inference_rate))
    for i, s in enumerate(lines):
        y = y0 + 20 + font_size + i * 1.7 * font_size
        doc += svg.Rect(x=0, y=0, width=size_em(len(s)), height='1em',
                        transform='translate(%s, %s) scale(1,-1)' % (ox, y), _class='back')
        doc += svg.Text(s, x=ox, y=y, fill='white')
    return str(doc)


def render_gen(args):
    fps_counter = utils.avg_fps_counter(30)
    det = Detector(args.model)
    labels = dict(enumerate(LABELS))
    allowed = None
    if args.filter:
        names = set(n.strip() for n in args.filter.split(','))
        allowed = set(i for i, n in labels.items() if n in names)
    get_color = make_get_color(args.color, labels)
    title = 'YOLO26n %dx%d object counter' % (det.size, det.size)
    tracker = ByteTracker(high=args.threshold)
    trails = collections.defaultdict(lambda: collections.deque(maxlen=TRAIL))
    u1, v1, u2, v2 = (float(s) for s in args.line.split(','))
    counter = line = None

    yield det.size, det.size

    output = None
    while True:
        tensor, layout, command = (yield output)
        inference_rate = next(fps_counter)
        if counter is None:     # the layout (camera image inside the model input) is known now
            line = (to_input(layout, u1, v1), to_input(layout, u2, v2))
            counter = LineCounter(*line)
        start = time.monotonic()
        d = det.detect(tensor.reshape(det.size, det.size, 3), tracker.low, args.top_k)
        if allowed is not None:
            d = d[[int(c) in allowed for c in d[:, 5]]]
        tracks = tracker.update(d)
        for t in tracks:
            trails[t.id].append(t.center)
        if len(trails) > 4 * len(tracker.tracks) + 64:      # forget the paths of dropped tracks
            alive = set(t.id for t in tracker.tracks)
            for k in [k for k in trails if k not in alive]:
                del trails[k]
        events = counter.update(tracks)
        inference_time = time.monotonic() - start
        if args.print:
            for tid, cls, way in events:
                print('%s #%d %s: IN %d OUT %d' % (way, tid, labels.get(cls, cls),
                                                    counter.total['IN'], counter.total['OUT']), flush=True)
        output = overlay(layout, title, line, tracks, trails, counter, labels, get_color,
                         inference_time, inference_rate)


def add_render_gen_args(parser):
    parser.add_argument('--model', required=True,
                        help='prefix of the YOLO26n files, e.g. ~/work/yolo26/yolo26n_480')
    parser.add_argument('--line', default='0.5,0,0.5,1',
                        help='counting line X1,Y1,X2,Y2 in fractions of the camera image')
    parser.add_argument('--top_k', type=int, default=100, help='Max number of objects to detect')
    parser.add_argument('--threshold', type=float, default=0.25,
                        help='Detection score that can start a track')
    parser.add_argument('--filter', default=None, help='Comma-separated list of labels to count')
    parser.add_argument('--color', default=None, help='Bounding box display color')
    parser.add_argument('--print', default=False, action='store_true', help='Print every count')


def main():
    run_app(add_render_gen_args, render_gen)


def main_server():
    run_server(add_render_gen_args, render_gen)
