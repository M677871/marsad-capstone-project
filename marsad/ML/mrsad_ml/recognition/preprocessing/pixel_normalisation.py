from __future__ import annotations

from typing import TYPE_CHECKING

from mrsad_ml.recognition.config.model_facts import (
    NORMALISATION_MEAN,
    NORMALISATION_STD,
    PIXEL_SCALE,
)

if TYPE_CHECKING:
    from torch import Tensor


def normalise(crops: Tensor) -> Tensor:
    """`(crops / 255 - 0.5) / 0.5`, in that order of operations."""
    normalised: Tensor = (crops / PIXEL_SCALE - NORMALISATION_MEAN) / NORMALISATION_STD
    return normalised
