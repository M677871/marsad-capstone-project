from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FaceDetectorConfig:
    """MTCNN, calibrated by the Phase 5 aligned evaluation (docs/ml.md)."""

    margin: int = 20
    min_face_size: int = 40
    min_probability: float = 0.95
