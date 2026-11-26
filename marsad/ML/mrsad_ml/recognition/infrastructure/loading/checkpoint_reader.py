from __future__ import annotations

from pathlib import Path

import torch
from torch import Tensor

from mrsad_ml.core.errors.ml_errors import ModelUnavailableError

_DROPPABLE_PREFIX = "logits."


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
