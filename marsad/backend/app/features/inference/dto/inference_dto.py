"""What the inference workers are given and what they return."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from mrsad_ml import ObjectDetectorConfig

if TYPE_CHECKING:
    pass


PoolStatus = Literal["ready", "not_started", "not_configured", "unavailable"]


@dataclass(frozen=True)
class WorkerConfig:
    """Everything a worker process needs."""

    checkpoint_path: str | None
    source: Literal["finetuned", "vggface2"]
    margin: int
    min_face_size: int
    min_probability: float
    torch_threads: int
    yolo_weights: str = ObjectDetectorConfig.weights
    yolo_image_size: int = ObjectDetectorConfig.image_size
    yolo_person_confidence: float = ObjectDetectorConfig.person_confidence
    yolo_phone_confidence: float = ObjectDetectorConfig.phone_confidence
    quality_gate: bool = False
    multi_face_channels_last: bool = True


@dataclass(frozen=True)
class FaceVector:
    box: tuple[float, float, float, float]
    probability: float
    embedding: tuple[float, ...]


@dataclass(frozen=True)
class PhotoFaces:
    """What one submitted photo contained."""

    faces: tuple[FaceVector, ...]
    error: str | None = None
    quality_reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class ObjectBox:
    box: tuple[float, float, float, float]
    confidence: float


@dataclass(frozen=True)
class SceneResult:
    """One exam frame: who is in it, and what they are holding."""

    faces: tuple[FaceVector, ...]
    people: tuple[ObjectBox, ...]
    phones: tuple[ObjectBox, ...]
    error: str | None = None


@dataclass(frozen=True)
class ModelInfo:
    source: str
    model_version: str
    dimensions: int
