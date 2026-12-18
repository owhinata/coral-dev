"""Counting workout repetitions from pose keypoints, by the rule of Ultralytics' AIGym.

For every tracked person, the angle at the middle of three keypoints (by default the right
shoulder, elbow and wrist) decides the stage: above up_angle the arm is "up"; going below
down_angle after "up" completes one repetition and makes it "down".
"""
import math

KPTS = (6, 8, 10)       # right shoulder, elbow, wrist (yolo26.KEYPOINTS)


def angle(a, b, c):
    """The angle at b, in degrees (0..180), between the lines to a and to c."""
    r = math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(a[1] - b[1], a[0] - b[0])
    d = abs(math.degrees(r))
    return d if d <= 180 else 360 - d


class Gym:
    def __init__(self, kpts=KPTS, up_angle=145.0, down_angle=90.0):
        self.kpts, self.up, self.down = tuple(kpts), up_angle, down_angle
        self.states = {}

    def update(self, tid, keypoints):
        """keypoints (17, 3) of track tid -> its state: dict(angle, count, stage). True as the second
        value when this frame completed a repetition."""
        s = self.states.setdefault(tid, dict(angle=0.0, count=0, stage='-'))
        s['angle'] = angle(*(keypoints[i][:2] for i in self.kpts))
        counted = False
        if s['angle'] < self.down:
            if s['stage'] == 'up':
                s['count'] += 1
                counted = True
            s['stage'] = 'down'
        elif s['angle'] > self.up:
            s['stage'] = 'up'
        return s, counted

    def forget(self, alive):
        """Drop the states of tracks that are gone."""
        for tid in [t for t in self.states if t not in alive]:
            del self.states[tid]
