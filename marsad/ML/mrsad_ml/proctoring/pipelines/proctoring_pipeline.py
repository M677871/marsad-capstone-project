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
