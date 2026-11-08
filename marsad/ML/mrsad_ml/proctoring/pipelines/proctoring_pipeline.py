"""The proctoring pipeline: one exam frame in, its faces, people and phones out.

Faces and objects come from the same decoded image, so a frame is decoded once. During
pre-attendance the faces are embedded (who has arrived); during monitoring they are only
detected, because the checks need to know a face is there, not whose it is.

The pipeline composes a `RecognitionPipeline` and an `ObjectDetector`; it decides nothing. What a
seat's state means is `rules/seat_checks.py`, and when it becomes an event
`tracking/proctoring_watcher.py`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mrsad_ml.proctoring.domain.scene import Scene

if TYPE_CHECKING:
    from PIL import Image

    from mrsad_ml.proctoring.contracts.object_detector import ObjectDetector
    from mrsad_ml.recognition.pipelines.recognition_pipeline import RecognitionPipeline


class ProctoringPipeline:
    def __init__(self, recognition: RecognitionPipeline, objects: ObjectDetector) -> None:
        self.recognition = recognition
        self.objects = objects

    def scene(self, image: Image.Image, *, embed_faces: bool) -> Scene:
        faces = self.recognition.faces(image, embed=embed_faces)
        found = self.objects.detect(image)
        return Scene(faces=tuple(faces), people=found.people, phones=found.phones)
