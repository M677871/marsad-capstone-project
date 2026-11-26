from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from torch import Tensor


Landmarks = tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class DetectedFace:
    """One detected face: where it is, how confident the detector was, and its aligned crop."""

    box: tuple[float, float, float, float]
    probability: float
    crop: Tensor
    landmarks: Landmarks | None = None

    @property
    def width(self) -> float:
        return self.box[2] - self.box[0]

    @property
    def height(self) -> float:
        return self.box[3] - self.box[1]
