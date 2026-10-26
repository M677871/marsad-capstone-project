"""The proctoring pipeline: one exam frame in, its faces, people and phones out.

Faces and objects come from the same decoded image, so a frame is decoded once. During
pre-attendance the faces are embedded (who has arrived); during monitoring they are only
detected, because the checks need to know a face is there, not whose it is.

The pipeline composes a `RecognitionPipeline` and an `ObjectDetector`; it decides nothing. What a
seat's state means is `proctoring/checks.py`, and when it becomes an event `proctoring/watcher.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

    from mrsad_ml.detection.objects import Detection
    from mrsad_ml.pipelines.recognition import EmbeddedFace, RecognitionPipeline
    from mrsad_ml.protocols import ObjectDetector


@dataclass(frozen=True)
class Scene:
    """Everything one exam frame contained."""

    faces: tuple[EmbeddedFace, ...]
    people: tuple[Detection, ...]
    phones: tuple[Detection, ...]


class ProctoringPipeline:
    def __init__(self, recognition: RecognitionPipeline, objects: ObjectDetector) -> None:
        self.recognition = recognition
        self.objects = objects

    def scene(self, image: Image.Image, *, embed_faces: bool) -> Scene:
        faces = self.recognition.faces(image, embed=embed_faces)
        found = self.objects.detect(image)
        return Scene(faces=tuple(faces), people=found.people, phones=found.phones)
