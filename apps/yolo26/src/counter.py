"""Counting tracked objects that cross a line, as Ultralytics' ObjectCounter does with a line region.

An object is counted once, when the step of its centre from the previous frame to this one
crosses the line segment. The direction decides IN or OUT: IN when it moves down across a line
that is wider than tall, or right across one that is taller than wide; OUT otherwise.
"""
from collections import defaultdict


def _side(p, a, b):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def crosses(p, q, a, b):
    """Whether the segment p-q crosses the segment a-b (touching counts)."""
    d1, d2 = _side(p, a, b), _side(q, a, b)
    d3, d4 = _side(a, p, q), _side(b, p, q)
    return d1 * d2 <= 0 and d3 * d4 <= 0 and (d1 != 0 or d2 != 0)


class LineCounter:
    def __init__(self, a, b):
        self.a, self.b = a, b
        self.last = {}                  # track id -> centre in the previous frame
        self.counted = set()
        self.total = {'IN': 0, 'OUT': 0}
        self.per_class = defaultdict(lambda: {'IN': 0, 'OUT': 0})

    def update(self, tracks):
        """tracks: objects with .id, .cls and .center. Returns the (id, cls, 'IN'|'OUT') counted now."""
        events = []
        seen = {}
        for t in tracks:
            cur = t.center
            seen[t.id] = cur
            prev = self.last.get(t.id)
            if prev is None or t.id in self.counted or not crosses(prev, cur, self.a, self.b):
                continue
            (x0, y0), (x1, y1) = self.a, self.b
            dx, dy = x1 - x0, y1 - y0
            moved = (cur[0] - prev[0]) * -dy + (cur[1] - prev[1]) * dx
            way = 'IN' if moved * (dx if abs(dx) >= abs(dy) else -dy) > 0 else 'OUT'
            self.counted.add(t.id)
            self.total[way] += 1
            self.per_class[t.cls][way] += 1
            events.append((t.id, t.cls, way))
        self.last.update(seen)
        if len(self.last) > 4096:       # forget long-gone tracks
            self.last = dict(list(self.last.items())[-1024:])
        return events
