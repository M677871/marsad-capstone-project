"""Stock YOLO11n (D-ML-4): its weights, input size and confidences, and the minimum box sizes."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ObjectDetectorConfig:
    """Stock YOLO11n (D-ML-4), nothing fine-tuned."""

    weights: str = "yolo11n.pt"
    image_size: int = 640
    person_confidence: float = 0.35
    #: Phones are small, often half-hidden, and the cost of missing one is higher than the cost
    #: of showing an instructor something that turns out to be a calculator.
    phone_confidence: float = 0.25
    #: Boxes whose shorter side is below this many pixels are dropped (0 keeps everything). An
    #: option, off: no labelled footage has shown what it is worth (docs/ML_PIPELINE.md, P-SIZE).
    min_person_size: float = 0.0
    min_phone_size: float = 0.0
