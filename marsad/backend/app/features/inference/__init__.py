"""Face and object inference: one process pool, the models loaded once per worker."""

from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.inference.dependencies.inference_dependencies import (
        get_inference_pool as get_inference_pool,
    )
    from app.features.inference.dto.inference_dto import FaceVector as FaceVector
    from app.features.inference.dto.inference_dto import ModelInfo as ModelInfo
    from app.features.inference.dto.inference_dto import ObjectBox as ObjectBox
    from app.features.inference.dto.inference_dto import PhotoFaces as PhotoFaces
    from app.features.inference.dto.inference_dto import PoolStatus as PoolStatus
    from app.features.inference.dto.inference_dto import SceneResult as SceneResult
    from app.features.inference.dto.inference_dto import WorkerConfig as WorkerConfig
    from app.features.inference.services import inference_pool as pool
    from app.features.inference.services.inference_pool import MAX_IMAGE_PIXELS as MAX_IMAGE_PIXELS
    from app.features.inference.services.inference_pool import FaceInference as FaceInference
    from app.features.inference.services.inference_pool import InferencePool as InferencePool
    from app.features.inference.services.inference_pool import (
        InferenceUnavailableError as InferenceUnavailableError,
    )
    from app.features.inference.services.matching_thresholds import (
        thresholds_from as thresholds_from,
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
    "get_inference_pool",
    "pool",
    "thresholds_from",
]

__getattr__ = lazy_exports(
    globals(),
    {
        "FaceInference": "app.features.inference.services.inference_pool:FaceInference",
        "FaceVector": "app.features.inference.dto.inference_dto:FaceVector",
        "InferencePool": "app.features.inference.services.inference_pool:InferencePool",
        "InferenceUnavailableError": (
            "app.features.inference.services.inference_pool:InferenceUnavailableError"
        ),
        "MAX_IMAGE_PIXELS": "app.features.inference.services.inference_pool:MAX_IMAGE_PIXELS",
        "ModelInfo": "app.features.inference.dto.inference_dto:ModelInfo",
        "ObjectBox": "app.features.inference.dto.inference_dto:ObjectBox",
        "PhotoFaces": "app.features.inference.dto.inference_dto:PhotoFaces",
        "PoolStatus": "app.features.inference.dto.inference_dto:PoolStatus",
        "SceneResult": "app.features.inference.dto.inference_dto:SceneResult",
        "WorkerConfig": "app.features.inference.dto.inference_dto:WorkerConfig",
        "get_inference_pool": (
            "app.features.inference.dependencies.inference_dependencies:get_inference_pool"
        ),
        "pool": "app.features.inference.services.inference_pool",
        "thresholds_from": "app.features.inference.services.matching_thresholds:thresholds_from",
    },
)
