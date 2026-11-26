from __future__ import annotations

from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from mrsad_ml.proctoring.config.model_facts import PERSON_CLASS, PHONE_CLASS
from mrsad_ml.proctoring.config.object_detector_config import ObjectDetectorConfig
from mrsad_ml.proctoring.domain.box_geometry import Box
from mrsad_ml.proctoring.domain.object_detections import SceneDetections
from mrsad_ml.proctoring.infrastructure.loading.yolo_weights import load_yolo
from mrsad_ml.proctoring.rules.detection_classes import people_and_phones


class YoloObjectDetector:
    """Wraps a stock YOLO model."""

    def __init__(
        self,
        weights: str | Path = ObjectDetectorConfig.weights,
        *,
        person_confidence: float = ObjectDetectorConfig.person_confidence,
        phone_confidence: float = ObjectDetectorConfig.phone_confidence,
        image_size: int = ObjectDetectorConfig.image_size,
        min_person_size: float = ObjectDetectorConfig.min_person_size,
        min_phone_size: float = ObjectDetectorConfig.min_phone_size,
    ) -> None:
        self._model = load_yolo(weights)

        self.person_confidence = person_confidence
        self.phone_confidence = phone_confidence
        self.image_size = image_size
        self.min_person_size = min_person_size
        self.min_phone_size = min_phone_size

    @classmethod
    def from_config(cls, config: ObjectDetectorConfig) -> YoloObjectDetector:
        return cls(
            config.weights,
            person_confidence=config.person_confidence,
            phone_confidence=config.phone_confidence,
            image_size=config.image_size,
            min_person_size=config.min_person_size,
            min_phone_size=config.min_phone_size,
        )

    def detect(self, image: Image.Image) -> SceneDetections:
        """People and phones in one frame."""
        frame = np.asarray(image.convert("RGB"))
        results = self._model.predict(
            frame,
            imgsz=self.image_size,
            conf=min(self.person_confidence, self.phone_confidence),
            classes=[PERSON_CLASS, PHONE_CLASS],
            verbose=False,
        )
        found = people_and_phones(
            _detections(results),
            person_confidence=self.person_confidence,
            phone_confidence=self.phone_confidence,
        )
        if self.min_person_size or self.min_phone_size:
            found = found.without_small(
                min_person_size=self.min_person_size, min_phone_size=self.min_phone_size
            )
        return found


def _detections(results: Iterable[Any]) -> Iterator[tuple[int, float, Box]]:
    for result in results:
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            continue
        for raw in boxes:
            cls = int(raw.cls.item())
            confidence = float(raw.conf.item())
            box: Box = tuple(float(v) for v in raw.xyxy[0].tolist())  # type: ignore[assignment]
            yield cls, confidence, box
