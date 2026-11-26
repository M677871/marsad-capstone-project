from __future__ import annotations

FLIP_TTA_TAG = "flip-tta-v1"


ALIGNMENT_TAG = "five-point-v1"


def alignment_tag(template: str) -> str:
    """The model_version tag for vectors made from crops aligned to `template`."""
    return f"{ALIGNMENT_TAG}:{template}"
