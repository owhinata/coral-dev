"""A small multi-object tracker in the manner of ByteTrack, with NumPy only.

Each track keeps a constant-velocity Kalman filter over the box centre, aspect ratio and height
(as ByteTrack and SORT do). Every frame the tracks are predicted and then matched to the
detections by box overlap (IoU), in two rounds: first the confident detections, then the weak
ones (ByteTrack's idea: a person half hidden behind another still extends their track). Matching
is greedy, highest IoU first, and only within the same class. Confident detections left over
start new tracks, which count only once they are matched again in the next frame (otherwise they
are dropped at once, so a detection that flickers across the threshold does not leave a trail of
one-frame tracks). Confirmed tracks that go unmatched for max_age frames are dropped.

    tracker = ByteTracker()
    for dets in frames:                 # (K, 6): x1 y1 x2 y2 score class
        for t in tracker.update(dets):  # the tracks matched in this frame
            t.id, t.cls, t.box, t.center
"""
import numpy as np


class KalmanFilter:
    """Constant velocity on (cx, cy, a, h): state (cx, cy, a, h, vcx, vcy, va, vh)."""

    STD_POS, STD_VEL = 1 / 20, 1 / 160

    def __init__(self):
        self.F = np.eye(8)
        self.F[:4, 4:] = np.eye(4)
        self.H = np.eye(4, 8)

    def initiate(self, z):
        mean = np.r_[z, np.zeros(4)]
        h = z[3]
        std = [2 * self.STD_POS * h, 2 * self.STD_POS * h, 1e-2, 2 * self.STD_POS * h,
               10 * self.STD_VEL * h, 10 * self.STD_VEL * h, 1e-5, 10 * self.STD_VEL * h]
        return mean, np.diag(np.square(std))

    def predict(self, mean, cov):
        h = mean[3]
        std = [self.STD_POS * h, self.STD_POS * h, 1e-2, self.STD_POS * h,
               self.STD_VEL * h, self.STD_VEL * h, 1e-5, self.STD_VEL * h]
        return self.F @ mean, self.F @ cov @ self.F.T + np.diag(np.square(std))

    def update(self, mean, cov, z):
        h = mean[3]
        r = np.diag(np.square([self.STD_POS * h, self.STD_POS * h, 1e-1, self.STD_POS * h]))
        s = self.H @ cov @ self.H.T + r
        k = np.linalg.solve(s, self.H @ cov).T
        return mean + k @ (z - self.H @ mean), cov - k @ s @ k.T


def to_xyah(box):
    x1, y1, x2, y2 = box
    w, h = x2 - x1, max(y2 - y1, 1e-6)
    return np.array([(x1 + x2) / 2, (y1 + y2) / 2, w / h, h])


def to_xyxy(xyah):
    cx, cy, a, h = xyah[:4]
    w = a * h
    return np.array([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2])


def iou(a, b):
    """IoU of every box in a (N, 4) with every box in b (M, 4)."""
    lt = np.maximum(a[:, None, :2], b[None, :, :2])
    rb = np.minimum(a[:, None, 2:], b[None, :, 2:])
    inter = np.prod(np.clip(rb - lt, 0, None), axis=2)
    area_a = np.prod(a[:, 2:] - a[:, :2], axis=1)
    area_b = np.prod(b[:, 2:] - b[:, :2], axis=1)
    return inter / np.maximum(area_a[:, None] + area_b[None, :] - inter, 1e-9)


class Track:
    def __init__(self, tid, box, score, cls, kf):
        self.id, self.cls, self.score = tid, int(cls), float(score)
        self.mean, self.cov = kf.initiate(to_xyah(box))
        self.box = np.asarray(box, dtype=np.float64)
        self.hits, self.missed = 1, 0
        self.index = -1         # row of the detections given to update() that this track matched last

    @property
    def center(self):
        return (self.box[0] + self.box[2]) / 2, (self.box[1] + self.box[3]) / 2

    def predicted_box(self):
        return to_xyxy(self.mean)


class ByteTracker:
    def __init__(self, high=0.25, low=0.1, match_iou=0.2, low_iou=0.5, max_age=30):
        """high: detections that can start a track; low: weakest detection still used.
        match_iou / low_iou: least overlap for a match in the first / second round.
        max_age: frames a track survives without a match."""
        self.high, self.low, self.match_iou, self.low_iou, self.max_age = high, low, match_iou, low_iou, max_age
        self.kf = KalmanFilter()
        self.tracks = []
        self.next_id = 1
        self.frame = 0

    def _match(self, tracks, dets, min_iou):
        """Greedy matching, highest IoU first, same class only. Returns pairs and the unmatched."""
        if not tracks or not len(dets):
            return [], list(range(len(tracks))), list(range(len(dets)))
        m = iou(np.array([t.predicted_box() for t in tracks]), dets[:, :4])
        m[np.array([t.cls for t in tracks])[:, None] != dets[None, :, 5].astype(int)] = 0
        pairs, used_t, used_d = [], set(), set()
        for flat in np.argsort(-m, axis=None):
            i, j = divmod(int(flat), m.shape[1])
            if m[i, j] < min_iou:
                break
            if i in used_t or j in used_d:
                continue
            pairs.append((i, j))
            used_t.add(i)
            used_d.add(j)
        return (pairs, [i for i in range(len(tracks)) if i not in used_t],
                [j for j in range(len(dets)) if j not in used_d])

    def _assign(self, t, d):
        t.mean, t.cov = self.kf.update(t.mean, t.cov, to_xyah(d[:4]))
        t.box = np.asarray(d[:4], dtype=np.float64)
        t.score = float(d[4])
        t.index = int(d[6])
        t.hits += 1
        t.missed = 0

    def update(self, dets):
        """dets (K, 6): x1 y1 x2 y2 score class. Returns the tracks matched in this frame; their
        index is the row of dets they matched (e.g. to find the keypoints of a person)."""
        dets = np.asarray(dets, dtype=np.float64).reshape(-1, 6)
        dets = np.concatenate([dets, np.arange(len(dets))[:, None]], 1)       # the row, as column 6
        for t in self.tracks:
            t.mean, t.cov = self.kf.predict(t.mean, t.cov)
        strong = dets[dets[:, 4] >= self.high]
        weak = dets[(dets[:, 4] >= self.low) & (dets[:, 4] < self.high)]

        pairs, rest, new = self._match(self.tracks, strong, self.match_iou)
        for i, j in pairs:
            self._assign(self.tracks[i], strong[j])
        left = [self.tracks[i] for i in rest]
        pairs2, rest2, _ = self._match(left, weak, self.low_iou)
        for i, j in pairs2:
            self._assign(left[i], weak[j])
        for i in rest2:
            left[i].missed += 1
        # a new track not matched in its second frame was noise
        self.tracks = [t for t in self.tracks if not (t.hits == 1 and t.missed > 0)]

        for j in new:
            t = Track(0, strong[j, :4], strong[j, 4], strong[j, 5], self.kf)
            t.index = int(strong[j, 6])
            if self.frame == 0:         # the first frame has nothing to confirm against
                t.hits = 2
            self.tracks.append(t)
        self.frame += 1
        self.tracks = [t for t in self.tracks if t.missed <= self.max_age]
        for t in self.tracks:           # ids go to confirmed tracks only
            if t.hits >= 2 and t.id == 0:
                t.id = self.next_id
                self.next_id += 1
        return [t for t in self.tracks if t.missed == 0 and t.hits >= 2]
