"""COCO mAP of detections made on the arrays from prepare_data.py."""
import contextlib
import io

import numpy as np


def coco_map(rows, data, size, count):
    """mAP50-95 and mAP50 (percent) over the first count validation images.

    rows (K, 7): image index, x1 y1 x2 y2 in pixels of the letterboxed model input, score, class.
    data: the directory with val<size>_meta.npy and annotations/instances_val2017.json.
    """
    from pycocotools.coco import COCO
    from pycocotools.cocoeval import COCOeval
    meta = np.load(f'{data}/val{size}_meta.npy')
    with contextlib.redirect_stdout(io.StringIO()):
        gt = COCO(f'{data}/annotations/instances_val2017.json')
    cats = sorted(gt.getCatIds())
    res = []
    for i, x1, y1, x2, y2, score, cls in rows:
        image_id, r, px, py, w, h = meta[int(i)]
        x1, x2 = np.clip((x1 - px) / r, 0, w), np.clip((x2 - px) / r, 0, w)     # back to the original image
        y1, y2 = np.clip((y1 - py) / r, 0, h), np.clip((y2 - py) / r, 0, h)
        res.append(dict(image_id=int(image_id), category_id=cats[int(cls)], score=float(score),
                        bbox=[float(x1), float(y1), float(x2 - x1), float(y2 - y1)]))
    with contextlib.redirect_stdout(io.StringIO()):
        e = COCOeval(gt, gt.loadRes(res), 'bbox')
        e.params.imgIds = [int(v) for v in meta[:count, 0]]
        e.evaluate()
        e.accumulate()
        e.summarize()
    return e.stats[0] * 100, e.stats[1] * 100


def with_index(i, det):
    """Detections (K, 6) of image i -> rows (K, 7) for coco_map."""
    return np.concatenate([np.full((len(det), 1), i, np.float32), det.astype(np.float32)], 1)
