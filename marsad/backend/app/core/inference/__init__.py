"""The inference process pool: face and YOLO models in worker processes, bytes in, vectors out.

Also the one function that turns the settings into the matching thresholds the API applies to
the vectors it gets back (`matching_thresholds.thresholds_from`)."""

from app.core.inference.matching_thresholds import thresholds_from
from app.core.inference.pool import (
    MAX_IMAGE_PIXELS,
    FaceInference,
    FaceVector,
    InferencePool,
    InferenceUnavailableError,
    ModelInfo,
    ObjectBox,
    PhotoFaces,
    PoolStatus,
    SceneResult,
    WorkerConfig,
)

__all__ = [
    "MAX_IMAGE_PIXELS",
    "FaceInference",
    "FaceVector",
    "InferencePool",
    "InferenceUnavailableError",
    "ModelInfo",
    "ObjectBox",
    "PhotoFaces",
    "PoolStatus",
    "SceneResult",
    "WorkerConfig",
    "thresholds_from",
]
