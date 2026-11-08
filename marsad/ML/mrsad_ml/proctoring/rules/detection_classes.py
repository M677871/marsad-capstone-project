"""Which of the object detector's boxes count: people and phones at or above their own
confidences (phones get a lower bar: config/object_detector_config.py says why). Every other
class is dropped here, so a proctoring frame never carries laptops, bottles or handbags.
"""

from __future__ import annotations

from collections.abc import Iterable

from mrsad_ml.proctoring.config.model_facts import PERSON_CLASS, PHONE_CLASS
from mrsad_ml.proctoring.domain.box_geometry import Box
from mrsad_ml.proctoring.domain.object_detections import Detection, SceneDetections


def people_and_phones(
    found: Iterable[tuple[int, float, Box]],
    *,
    person_confidence: float,
    phone_confidence: float,
) -> SceneDetections:
    """`found`: (COCO class id, confidence, box) per detection, in the detector's order."""
    people: list[Detection] = []
    phones: list[Detection] = []
    for cls, confidence, box in found:
        if cls == PERSON_CLASS and confidence >= person_confidence:
            people.append(Detection(box, confidence, "person"))
        elif cls == PHONE_CLASS and confidence >= phone_confidence:
            phones.append(Detection(box, confidence, "phone"))
    return SceneDetections(people=tuple(people), phones=tuple(phones))
