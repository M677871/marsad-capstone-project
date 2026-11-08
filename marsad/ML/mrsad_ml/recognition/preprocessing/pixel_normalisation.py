"""Pixel normalisation: 0-255 crops into the range the face network was trained on.

Preprocessing must match training exactly: `(x/255 - 0.5) / 0.5`, the numbers in
`config/model_facts.py`. MTCNN returns raw 0-255 crops (`post_process=False`), so this is the one
place the convention exists. Plain arithmetic on the tensor it is given: no torch import.
"""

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
