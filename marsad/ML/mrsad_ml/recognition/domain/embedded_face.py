from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mrsad_ml.recognition.domain.detected_face import Landmarks
    from mrsad_ml.recognition.domain.face_quality import FaceQuality


@dataclass(frozen=True)
class EmbeddedFace:
    """One face found in an image."""

    box: tuple[float, float, float, float]
    probability: float
    embedding: tuple[float, ...]
    landmarks: Landmarks | None = None
    quality: FaceQuality | None = None
