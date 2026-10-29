"""The inference process pool: face and YOLO models in worker processes, bytes in, vectors out."""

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
]
