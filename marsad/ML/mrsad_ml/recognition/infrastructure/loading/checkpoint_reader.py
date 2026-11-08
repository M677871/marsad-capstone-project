"""Reading the team's fine-tuned checkpoint (`ML/finetuned_facenet_arcface_final.pth`).

It is a bare `InceptionResnetV1` backbone `state_dict` that still carries the VGGFace2 `logits.*`
classifier keys; the v2 notebook saves a training checkpoint dict that holds one instead. Only the
`logits.*` keys are dropped (D-ML-1): the backbone is built with no classifier, and every other key
must then match exactly.
"""

from __future__ import annotations

from pathlib import Path

import torch
from torch import Tensor

from mrsad_ml.core.errors.ml_errors import ModelUnavailableError

# Keys the fine-tuned checkpoint carries from its VGGFace2 ancestry. The backbone is built with
# `classify=False`, so it has no `logits` layer to load them into. This is the ONLY prefix that
# may be dropped.
_DROPPABLE_PREFIX = "logits."


# The v2 notebook saves a training checkpoint dict rather than a bare state_dict.
_STATE_DICT_KEYS = ("backbone_state_dict", "state_dict", "model_state_dict")


def strip_classifier(state: dict[str, Tensor]) -> tuple[dict[str, Tensor], int]:
    kept = {key: value for key, value in state.items() if not key.startswith(_DROPPABLE_PREFIX)}
    return kept, len(state) - len(kept)


def unwrap_state_dict(loaded: object, path: Path) -> dict[str, Tensor]:
    """Accept either a bare state_dict or a training checkpoint that contains one."""
    if not isinstance(loaded, dict):
        raise ModelUnavailableError(
            f"{path.name}: expected a state_dict, got {type(loaded).__name__}"
        )
    for key in _STATE_DICT_KEYS:
        inner = loaded.get(key)
        if isinstance(inner, dict):
            return {str(k): v for k, v in inner.items()}
    if any(not isinstance(value, torch.Tensor) for value in loaded.values()):
        raise ModelUnavailableError(
            f"{path.name}: not a state_dict and contains none of {_STATE_DICT_KEYS}"
        )
    return {str(k): v for k, v in loaded.items()}
