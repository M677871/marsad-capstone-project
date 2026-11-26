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
