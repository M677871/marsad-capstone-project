from fastapi import Request

from app.features.proctoring.clips.dependencies.clip_runtime import ClipRuntime
from app.features.proctoring.services.live_exam_registry import LiveExamRegistry
from app.shared.rate_limit import FailureRateLimiter


def get_live_exams(request: Request) -> LiveExamRegistry:
    registry: LiveExamRegistry = request.app.state.live_exams
    return registry


def get_clip_runtime(request: Request) -> ClipRuntime:
    clips: ClipRuntime = request.app.state.clips
    return clips


def get_camera_pair_limiter(request: Request) -> FailureRateLimiter:
    limiter: FailureRateLimiter = request.app.state.camera_pair_limiter
    return limiter
