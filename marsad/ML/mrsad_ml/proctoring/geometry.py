"""Box geometry for seat zones and the person tracker: pure arithmetic on (x1, y1, x2, y2).
"""

from __future__ import annotations

Box = tuple[float, float, float, float]


def area(box: Box) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def intersection(a: Box, b: Box) -> float:
    left, top = max(a[0], b[0]), max(a[1], b[1])
    right, bottom = min(a[2], b[2]), min(a[3], b[3])
    return max(0.0, right - left) * max(0.0, bottom - top)


def iou(a: Box, b: Box) -> float:
    union = area(a) + area(b) - intersection(a, b)
    return intersection(a, b) / union if union > 0 else 0.0


def containment(inner: Box, outer: Box) -> float:
    """How much of `inner` lies inside `outer`, 0..1.

    Used rather than IoU when the two boxes are different kinds of thing: a face inside a person,
    or a phone overlapping a seat. IoU would punish the size difference and hide a real overlap.
    """
    small = area(inner)
    return intersection(inner, outer) / small if small > 0 else 0.0


def centre(box: Box) -> tuple[float, float]:
    return ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
