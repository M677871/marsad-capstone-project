"""One face found in an image, as the recognition pipeline returns it: box, probability, vector,
landmarks and, when asked for, its quality measurements.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mrsad_ml.recognition.domain.detected_face import Landmarks
    from mrsad_ml.recognition.domain.face_quality import FaceQuality


@dataclass(frozen=True)
class EmbeddedFace:
    """One face found in an image."""

    #: (x1, y1, x2, y2) in the image's pixel coordinates.
    box: tuple[float, float, float, float]
    probability: float
    #: The 512-d unit vector, or () when the caller asked for detection only.
    embedding: tuple[float, ...]
    #: MTCNN's five landmarks (eyes, nose, mouth corners), when the detector provides them.
    landmarks: Landmarks | None = None
    #: The crop's quality measurements, when the caller asked for them (enrollment's gate).
    quality: FaceQuality | None = None
