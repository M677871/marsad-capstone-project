"""MTCNN's settings, calibrated by the Phase 5 aligned evaluation (docs/ML_EVALUATION.md)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FaceDetectorConfig:
    """MTCNN, calibrated by the Phase 5 aligned evaluation (docs/ML_EVALUATION.md)."""

    #: Pixels of context around the detected box, scaled to the crop.
    margin: int = 20
    #: Faces smaller than this (in pixels, either side) are ignored.
    min_face_size: int = 40
    #: Detections below this probability are ignored.
    min_probability: float = 0.95
