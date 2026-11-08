"""One detected face: where it is, how sure the detector was, its 160x160 crop and its landmarks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from torch import Tensor


#: MTCNN's five landmarks, (x, y) each: left eye, right eye, nose, left and right mouth corner.
Landmarks = tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class DetectedFace:
    """One detected face: where it is, how confident the detector was, and its aligned crop."""

    #: (x1, y1, x2, y2) in the original image's pixel coordinates.
    box: tuple[float, float, float, float]
    probability: float
    #: (3, 160, 160) float tensor, values 0-255.
    crop: Tensor
    #: The five landmarks MTCNN found with this face, in the image's coordinates.
    landmarks: Landmarks | None = None

    @property
    def width(self) -> float:
        return self.box[2] - self.box[0]

    @property
    def height(self) -> float:
        return self.box[3] - self.box[1]
