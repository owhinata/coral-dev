"""edgetpuvision detection with YOLO26n instead of an SSD model.

edgetpuvision (apps/edgetpuvision) hands every frame to a render generator as an
RGB image of the model's input size (letterboxed by glbox on the GPU) and draws
the SVG it gets back. This generator runs the three-segment YOLO26n (yolo26.py,
deployed next to this file) on that image and reuses edgetpuvision's detection
overlay.

usage, on the board with apps/edgetpuvision deployed:
  ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/edgetpuvision_detect.py \
      main | main_server  --model PREFIX [options]
  main: HDMI display, main_server: browser (http://<board>:4664/)
  PREFIX: the files written by this app, e.g. ~/work/yolo26/yolo26n_320
"""
import time

import numpy as np
from pycoral.adapters.detect import BBox, Object

from edgetpuvision import utils
from edgetpuvision.apps import run_app, run_server
from edgetpuvision.detect import make_get_color, overlay, print_results
from yolo26 import LABELS, Detector


def render_gen(args):
    fps_counter = utils.avg_fps_counter(30)
    det = Detector(args.model)
    labels = dict(enumerate(LABELS))
    filtered = set(l.strip() for l in args.filter.split(',')) if args.filter else None
    get_color = make_get_color(args.color, labels)
    title = 'YOLO26n %dx%d' % (det.size, det.size)
    draw_overlay = True

    yield det.size, det.size

    output = None
    while True:
        tensor, layout, command = (yield output)
        inference_rate = next(fps_counter)
        if draw_overlay:
            start = time.monotonic()
            d = det.detect(tensor.reshape(det.size, det.size, 3), args.threshold, args.top_k)
            inference_time = time.monotonic() - start
            objs = [Object(int(c), float(s), BBox(*map(float, (x1, y1, x2, y2)))) for x1, y1, x2, y2, s, c in d]
            if filtered:
                objs = [o for o in objs if labels[o.id] in filtered]
            objs = [o for o in objs
                    if args.min_area <= o.bbox.scale(1.0 / det.size, 1.0 / det.size).area <= args.max_area]
            if args.print:
                print_results(inference_rate, objs)
            output = overlay(title, objs, get_color, labels, inference_time, inference_rate, layout)
        else:
            output = None
        if command == 'o':
            draw_overlay = not draw_overlay


def add_render_gen_args(parser):
    parser.add_argument('--model', required=True,
                        help='prefix of the YOLO26n files, e.g. ~/work/yolo26/yolo26n_320')
    parser.add_argument('--top_k', type=int, default=50, help='Max number of objects to detect')
    parser.add_argument('--threshold', type=float, default=0.25, help='Detection threshold')
    parser.add_argument('--min_area', type=float, default=0.0, help='Min bounding box area')
    parser.add_argument('--max_area', type=float, default=1.0, help='Max bounding box area')
    parser.add_argument('--filter', default=None, help='Comma-separated list of allowed labels')
    parser.add_argument('--color', default=None, help='Bounding box display color')
    parser.add_argument('--print', default=False, action='store_true', help='Print inference results')


def main():
    run_app(add_render_gen_args, render_gen)


def main_server():
    run_server(add_render_gen_args, render_gen)
