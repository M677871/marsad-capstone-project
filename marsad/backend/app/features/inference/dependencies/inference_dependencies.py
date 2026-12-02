from fastapi import Request

from app.features.inference.services.inference_pool import InferencePool


def get_inference_pool(request: Request) -> InferencePool:
    pool: InferencePool = request.app.state.inference_pool
    return pool
