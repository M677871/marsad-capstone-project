"""An enrollment photo's face quality: the measurements, and the verdict with its reasons."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FaceQuality:
    sharpness: float
    brightness: float
    contrast: float
    face_size: float
    yaw: float
    roll: float
    probability: float


@dataclass(frozen=True)
class QualityVerdict:
    quality: FaceQuality
    #: Empty when the face passes; otherwise the reason codes above, in check order.
    reasons: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.reasons
