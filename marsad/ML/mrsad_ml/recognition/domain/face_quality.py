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
    reasons: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.reasons
