"""The recognition pipeline: an image in, every face's box, probability and vector out.

It only composes the pieces — a `FaceDetector` finds and crops the faces, an `Embedder` turns
the crops into vectors — and holds no logic of its own. Matching is not here: the candidate
scores come from a pgvector search in the backend, and the decision from `matching/decision.py`.

The images are never written anywhere; they exist for the length of one call.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from mrsad_ml.detection.faces import Landmarks, stack
from mrsad_ml.quality.checks import FaceQuality, measure

if TYPE_CHECKING:
    from PIL import Image

    from mrsad_ml.embedding.facenet import EmbedderInfo
    from mrsad_ml.protocols import Embedder, FaceDetector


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
        (quality/checks.py), which cost no model.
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
