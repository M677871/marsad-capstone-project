"""Person and phone detection with YOLO (plan §10, D-ML-4).

Stock pretrained Ultralytics weights (`yolo11n.pt`), nothing fine-tuned. The spec asks for
off-the-shelf object detection and that is what this is — the only model this project trains is
the face embedder, and that happens offline in Colab.

Two COCO classes matter:

* **0, person** — how many bodies are in a seat, and where.
* **67, cell phone** — the one object the spec names.

Everything else the model finds is discarded before it leaves this module. A proctoring system
that also reported laptops, bottles and handbags would bury the three things that matter.

**Licence:** Ultralytics is AGPL-3.0. Acceptable for this academic project and recorded as
D-ML-4; it is worth knowing before anyone ships this commercially.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from mrsad_ml.config import PERSON_CLASS, PHONE_CLASS, ObjectDetectorConfig
from mrsad_ml.errors import ModelUnavailableError
from mrsad_ml.proctoring.geometry import Box

#: The defaults, kept in config (why phones get a lower bar is explained there).
DEFAULT_PERSON_CONFIDENCE = ObjectDetectorConfig.person_confidence
DEFAULT_PHONE_CONFIDENCE = ObjectDetectorConfig.phone_confidence


@dataclass(frozen=True)
class Detection:
    box: Box
    confidence: float
    label: str


@dataclass(frozen=True)
class SceneDetections:
    people: tuple[Detection, ...]
    phones: tuple[Detection, ...]

    @property
    def total(self) -> int:
        return len(self.people) + len(self.phones)

    def without_small(self, *, min_person_size: float, min_phone_size: float) -> SceneDetections:
        """The same detections less the boxes whose shorter side is below the minimum."""
        return SceneDetections(
            people=tuple(d for d in self.people if _shorter_side(d.box) >= min_person_size),
            phones=tuple(d for d in self.phones if _shorter_side(d.box) >= min_phone_size),
        )


def _shorter_side(box: Box) -> float:
    return min(box[2] - box[0], box[3] - box[1])


class YoloObjectDetector:
    """Wraps a stock YOLO model. One instance per inference worker process.

    Implements `protocols.ObjectDetector`.
    """

    def __init__(
        self,
        weights: str | Path = ObjectDetectorConfig.weights,
        *,
        person_confidence: float = DEFAULT_PERSON_CONFIDENCE,
        phone_confidence: float = DEFAULT_PHONE_CONFIDENCE,
        image_size: int = ObjectDetectorConfig.image_size,
        min_person_size: float = ObjectDetectorConfig.min_person_size,
        min_phone_size: float = ObjectDetectorConfig.min_phone_size,
    ) -> None:
        try:
            from ultralytics import YOLO  # type: ignore[attr-defined]
        except ImportError as exc:  # pragma: no cover - the dependency is pinned
            raise ModelUnavailableError(
                "ultralytics is not installed, so proctoring cannot run"
            ) from exc

        path = Path(weights)
        if path.suffix == ".pt" and not path.is_file() and path.name != str(weights):
            # An explicit path that does not exist is a mistake worth naming; a bare filename
            # like "yolo11n.pt" is a model Ultralytics knows how to fetch.
            raise ModelUnavailableError(f"YOLO weights not found at {path}")
        try:
            self._model = YOLO(str(weights))
        except Exception as exc:
            raise ModelUnavailableError(
                f"could not load YOLO weights {weights!r}: {exc}. "
                "They download once on first use and need network access that time only."
            ) from exc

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
        """People and phones in one frame. Everything else is dropped."""
        frame = np.asarray(image.convert("RGB"))
        # `verbose=False` because Ultralytics otherwise prints a line per frame, which at 5 fps
        # is a log nobody can read.
        results = self._model.predict(
            frame,
            imgsz=self.image_size,
            conf=min(self.person_confidence, self.phone_confidence),
            classes=[PERSON_CLASS, PHONE_CLASS],
            verbose=False,
        )
        people: list[Detection] = []
        phones: list[Detection] = []
        for result in results:
            # `boxes` is None when the model found nothing at all, which is the common case for
            # an empty corner of a room.
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue
            for raw in boxes:
                cls = int(raw.cls.item())
                confidence = float(raw.conf.item())
                box: Box = tuple(float(v) for v in raw.xyxy[0].tolist())  # type: ignore[assignment]
                if cls == PERSON_CLASS and confidence >= self.person_confidence:
                    people.append(Detection(box, confidence, "person"))
                elif cls == PHONE_CLASS and confidence >= self.phone_confidence:
                    phones.append(Detection(box, confidence, "phone"))
        found = SceneDetections(people=tuple(people), phones=tuple(phones))
        if self.min_person_size or self.min_phone_size:
            found = found.without_small(
                min_person_size=self.min_person_size, min_phone_size=self.min_phone_size
            )
        return found
