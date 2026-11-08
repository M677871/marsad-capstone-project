"""The object detector's role: the people and phones in one frame, everything else dropped.

Implemented by `YoloObjectDetector`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from PIL import Image

    from mrsad_ml.proctoring.domain.object_detections import SceneDetections


class ObjectDetector(Protocol):
    """The people and phones in one frame; everything else dropped."""

    def detect(self, image: Image.Image) -> SceneDetections: ...
