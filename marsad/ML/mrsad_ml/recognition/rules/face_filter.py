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
