from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ObjectDetectorConfig:
    """Stock YOLO11n (D-ML-4), nothing fine-tuned."""

    weights: str = "yolo11n.pt"
    image_size: int = 640
    person_confidence: float = 0.35
    phone_confidence: float = 0.25
    min_person_size: float = 0.0
    min_phone_size: float = 0.0
