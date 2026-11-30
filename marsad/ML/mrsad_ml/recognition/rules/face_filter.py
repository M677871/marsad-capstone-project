from __future__ import annotations

from typing import Any

# MTCNN's first stage (P-Net) scans an image pyramid with a 12-pixel window, scaled so that a face
# of min_face_size fills it (facenet-pytorch, detect_face).
PNET_WINDOW = 12.0


def has_search_scale(width: int, height: int, min_face_size: int) -> bool:
    """Whether MTCNN can search an image this size for faces of at least min_face_size.

    False when the shorter side is under one window even at the first scale (under 40 px for the
    default minimum): the pyramid is empty, and facenet-pytorch then raises (torch.cat of no
    boxes) instead of finding nothing. The arithmetic is the library's own, so the boundary is
    exactly where it raises, for any min_face_size.
    """
    return min(width, height) * (PNET_WINDOW / min_face_size) >= PNET_WINDOW


def keeps_face(probability: Any, box: Any, *, min_probability: float, min_face_size: int) -> bool:
    """True when the detector is sure enough of this face and both sides are large enough."""
    return bool(
        probability is not None
        and probability >= min_probability
        and _is_large_enough(box, min_face_size)
    )


def _is_large_enough(box: Any, minimum: int) -> bool:
    return bool((box[2] - box[0]) >= minimum and (box[3] - box[1]) >= minimum)
