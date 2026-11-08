"""Which of MTCNN's detections count as faces: sure enough, and large enough on both sides.

The values compared are MTCNN's own (float32 numpy scalars and box rows) and are not converted
first: NumPy compares a float32 with a Python float in float32, so a probability stored as
0.89999997 clears a 0.9 minimum, as it always has (the characterization tests pin it).
"""

from __future__ import annotations

from typing import Any


def keeps_face(probability: Any, box: Any, *, min_probability: float, min_face_size: int) -> bool:
    """True when the detector is sure enough of this face and both sides are large enough."""
    return bool(
        probability is not None
        and probability >= min_probability
        and _is_large_enough(box, min_face_size)
    )


def _is_large_enough(box: Any, minimum: int) -> bool:
    return bool((box[2] - box[0]) >= minimum and (box[3] - box[1]) >= minimum)
