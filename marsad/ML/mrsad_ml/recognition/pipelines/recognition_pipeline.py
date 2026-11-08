"""The recognition pipeline: an image in, every face's box, probability and vector out.

It only composes the pieces — a `FaceDetector` finds and crops the faces, an `Embedder` turns
the crops into vectors — and holds no logic of its own. Matching is not here: the candidate
scores come from a pgvector search in the backend, and the decision from `rules/match_rule.py`.

The images are never written anywhere; they exist for the length of one call.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mrsad_ml.recognition.domain.embedded_face import EmbeddedFace
from mrsad_ml.recognition.infrastructure.inference.face_batching import stack
from mrsad_ml.recognition.preprocessing.quality_measurements import measure

if TYPE_CHECKING:
    from PIL import Image

    from mrsad_ml.recognition.contracts.embedder import Embedder
    from mrsad_ml.recognition.contracts.face_detector import FaceDetector
    from mrsad_ml.recognition.domain.embedder_info import EmbedderInfo


class RecognitionPipeline:
    def __init__(self, detector: FaceDetector, embedder: Embedder) -> None:
        self.detector = detector
        self.embedder = embedder

    @property
    def info(self) -> EmbedderInfo:
        """Which model produced the vectors — stored with each one as `model_version`."""
        return self.embedder.info

    def faces(
        self, image: Image.Image, *, embed: bool = True, quality: bool = False
    ) -> list[EmbeddedFace]:
        """Every face, most confident first. With `embed=False`, detection only: the proctoring
        checks need to know a face is there, not whose it is, and embedding is the expensive half.
        With `quality=True`, each face also carries its crop's quality measurements
        (preprocessing/quality_measurements.py), which cost no model.
        """
        found = self.detector.detect(image)
        if not found:
            return []
        measured = [
            measure(face.crop, face.box, face.landmarks, face.probability) if quality else None
            for face in found
        ]
        if not embed:
            return [
                EmbeddedFace(face.box, face.probability, (), face.landmarks, measurement)
                for face, measurement in zip(found, measured, strict=True)
            ]
        # One batch per image, so a frame is embedded in a single forward pass.
        vectors = self.embedder.embed(stack(found))
        return [
            EmbeddedFace(
                box=face.box,
                probability=face.probability,
                embedding=tuple(float(value) for value in vector),
                landmarks=face.landmarks,
                quality=measurement,
            )
            for face, vector, measurement in zip(found, vectors, measured, strict=True)
        ]
