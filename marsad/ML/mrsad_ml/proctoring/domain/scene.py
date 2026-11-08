"""Everything one exam frame contained: its faces, people and phones."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mrsad_ml.proctoring.domain.object_detections import Detection
    from mrsad_ml.recognition.domain.embedded_face import EmbeddedFace


@dataclass(frozen=True)
class Scene:
    """Everything one exam frame contained."""

    faces: tuple[EmbeddedFace, ...]
    people: tuple[Detection, ...]
    phones: tuple[Detection, ...]
