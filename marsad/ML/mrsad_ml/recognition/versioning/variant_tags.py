"""The fixed tags that name each pipeline variant's embedding space (with `derived_version`)."""

from __future__ import annotations

#: Changing what this wrapper computes means changing this tag, so the version changes with it.
FLIP_TTA_TAG = "flip-tta-v1"


#: Changing the template or the transform means changing this tag (and so the model_version).
ALIGNMENT_TAG = "five-point-v1"


def alignment_tag(template: str) -> str:
    """The model_version tag for vectors made from crops aligned to `template`."""
    return f"{ALIGNMENT_TAG}:{template}"
