"""The four roles a model plays in Mrsad, as small interfaces.

Callers (the pipelines, the backend's worker, the evaluation harness) depend on these, never on a
concrete model class, so a model can be swapped without editing them: anything with the right
methods fits, and mypy checks that it does.

| Protocol         | Implemented by                                 |
|------------------|------------------------------------------------|
| `FaceDetector`   | `MtcnnFaceDetector` (detection/faces.py)       |
| `Embedder`       | `FaceEmbedder` (embedding/facenet.py)          |
| `Matcher`        | `ThresholdMatcher` (matching/decision.py)      |
| `ObjectDetector` | `YoloObjectDetector` (detection/objects.py)    |

They are deliberately thin: one method each (plus `info` for the embedder, whose
`model_version` is what keeps vectors from different models apart).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from PIL import Image
    from torch import Tensor

    from mrsad_ml.detection.faces import DetectedFace
    from mrsad_ml.detection.objects import SceneDetections
    from mrsad_ml.embedding.facenet import EmbedderInfo
    from mrsad_ml.matching.decision import Candidate, MatchDecision


class FaceDetector(Protocol):
    """Every face in an image, most confident first, each with its aligned crop."""

    def detect(self, image: Image.Image) -> list[DetectedFace]: ...


class Embedder(Protocol):
    """Aligned crops (N, 3, 160, 160), values 0-255, to (N, 512) unit vectors."""

    @property
    def info(self) -> EmbedderInfo: ...

    def embed(self, crops: Tensor) -> Tensor: ...


class Matcher(Protocol):
    """A face's scored roster (best photo per student) to accept, review or reject."""

    def decide(self, candidates: Iterable[Candidate]) -> MatchDecision: ...


class ObjectDetector(Protocol):
    """The people and phones in one frame; everything else dropped."""

    def detect(self, image: Image.Image) -> SceneDetections: ...
