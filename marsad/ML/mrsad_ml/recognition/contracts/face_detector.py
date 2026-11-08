"""The face detector's role: every face in an image, most confident first, each with its crop.

Implemented by `MtcnnFaceDetector` (infrastructure/inference/mtcnn_face_detector.py).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from PIL import Image

    from mrsad_ml.recognition.domain.detected_face import DetectedFace


class FaceDetector(Protocol):
    """Every face in an image, most confident first, each with its aligned crop."""

    def detect(self, image: Image.Image) -> list[DetectedFace]: ...
