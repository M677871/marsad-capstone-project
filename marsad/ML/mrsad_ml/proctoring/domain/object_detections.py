"""What the object detector found in one frame: people and phones, everything else dropped."""

from __future__ import annotations

from dataclasses import dataclass

from mrsad_ml.proctoring.domain.box_geometry import Box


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
