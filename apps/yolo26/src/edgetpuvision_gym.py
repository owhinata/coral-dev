"""Workout repetition counting with YOLO26n-pose in edgetpuvision, like Ultralytics' AIGym.

Every frame, YOLO26n-pose finds the people and their 17 keypoints (yolo26.py); the people are
tracked (tracker.py), and for each one the angle at the elbow (or at the middle of the three
keypoints given with --kpts) counts the repetitions (gym.py). The overlay shows the skeletons,
and next to the middle keypoint the angle, the count and the stage.

usage, on the board with apps/edgetpuvision deployed:
  ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/edgetpuvision_gym.py \
      main | main_server  --model PREFIX [--kpts 6,8,10] [--up_angle 145] [--down_angle 90] [options]
  main: HDMI display, main_server: browser (http://<board>:4664/)
  PREFIX: the pose model, e.g. ~/work/yolo26/yolo26n-pose_480
"""
import time

from edgetpuvision import svg, utils
from edgetpuvision.apps import run_app, run_server
from edgetpuvision.detect import CSS_STYLES, size_em

from gym import KPTS, Gym
from tracker import ByteTracker
from yolo26 import SKELETON, Detector

VISIBLE = 0.5       # keypoints drawn when at least this likely to be visible


def overlay(layout, title, people, gym, inference_time, inference_rate):
    """people: (track, keypoints (17, 3) in model-input pixels) of this frame."""
    x0, y0, width, height = layout.window
    iw, ih = layout.inference_size
    sx, sy = layout.size[0] / iw, layout.size[1] / ih     # model input -> overlay coordinates
    font_size = 0.03 * height
    doc = svg.Svg(width=width, height=height, viewBox='%s %s %s %s' % layout.window,
                  font_size=font_size, font_family='monospace', font_weight=500)
    defs = svg.Defs()
    defs += CSS_STYLES
    doc += defs

    for t, k in people:
        p = [(x * sx, y * sy, v) for x, y, v in k]
        for a, b in SKELETON:
            if p[a][2] >= VISIBLE and p[b][2] >= VISIBLE:
                doc += svg.Line(x1=p[a][0], y1=p[a][1], x2=p[b][0], y2=p[b][1],
                                style='stroke:lime;stroke-width:0.15em')
        for x, y, v in p:
            if v >= VISIBLE:
                doc += svg.Circle(cx=x, cy=y, r='0.2em', style='fill:yellow')
        a, b, c = (p[i] for i in gym.kpts)
        doc += svg.Path(d='M %.1f %.1f L %.1f %.1f L %.1f %.1f' % (a[0], a[1], b[0], b[1], c[0], c[1]),
                        style='stroke:magenta;stroke-width:0.3em;fill:none')
        s = gym.states[t.id]
        # No '#': the browser client loads the SVG as an unescaped data: URL, where '#' ends it.
        caption = 'id:%d %.0f deg  count %d  %s' % (t.id, s['angle'], s['count'], s['stage'])
        doc += svg.Rect(x=b[0], y=b[1], width=size_em(len(caption)), height='1.2em', fill='magenta')
        text = svg.Text(x=b[0], y=b[1], fill='black')
        text += svg.TSpan(caption, dy='1em')
        doc += text

    ox = x0 + 20
    lines = [title, 'People: %d  Inference: %.1f ms (%.1f fps)' % (len(people), inference_time * 1000,
                                                                 inference_rate)]
    for i, s in enumerate(lines):
        y = y0 + 20 + font_size + i * 1.7 * font_size
        doc += svg.Rect(x=0, y=0, width=size_em(len(s)), height='1em',
                        transform='translate(%s, %s) scale(1,-1)' % (ox, y), _class='back')
        doc += svg.Text(s, x=ox, y=y, fill='white')
    return str(doc)


def render_gen(args):
    fps_counter = utils.avg_fps_counter(30)
    det = Detector(args.model)
    assert det.nk, 'needs the pose model (yolo26n-pose_<size>)'
    title = 'YOLO26n-pose %dx%d workout counter' % (det.size, det.size)
    tracker = ByteTracker(high=args.threshold)
    gym = Gym(tuple(int(i) for i in args.kpts.split(',')), args.up_angle, args.down_angle)

    yield det.size, det.size

    output = None
    while True:
        tensor, layout, command = (yield output)
        inference_rate = next(fps_counter)
        start = time.monotonic()
        d = det.detect(tensor.reshape(det.size, det.size, 3), tracker.low, args.top_k)
        keypoints = det.keypoints
        people = []
        for t in tracker.update(d):
            k = keypoints[t.index]
            s, counted = gym.update(t.id, k)
            people.append((t, k))
            if counted and args.print:
                print('COUNT id:%d %d' % (t.id, s['count']), flush=True)
        gym.forget(set(t.id for t in tracker.tracks))
        inference_time = time.monotonic() - start
        output = overlay(layout, title, people, gym, inference_time, inference_rate)


def add_render_gen_args(parser):
    parser.add_argument('--model', required=True,
                        help='prefix of the YOLO26n-pose files, e.g. ~/work/yolo26/yolo26n-pose_480')
    parser.add_argument('--kpts', default=','.join(map(str, KPTS)),
                        help='three keypoints, the angle is at the middle one (default: right shoulder, elbow, wrist)')
    parser.add_argument('--up_angle', type=float, default=145.0, help='above this angle the stage is up')
    parser.add_argument('--down_angle', type=float, default=90.0,
                        help='going below this angle after up counts one repetition')
    parser.add_argument('--top_k', type=int, default=20, help='Max number of people to detect')
    parser.add_argument('--threshold', type=float, default=0.25, help='Detection score that can start a track')
    parser.add_argument('--print', default=False, action='store_true', help='Print every repetition')


def main():
    run_app(add_render_gen_args, render_gen)


def main_server():
    run_server(add_render_gen_args, render_gen)
