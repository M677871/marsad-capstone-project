"""Exam proctoring (spec §4.5, decision D1).

What other code may use: the router, the four tables, `exam_service` (the lifecycle, events and
pairing, as callers reach them), the live exam registry, the ticker's jobs, and the camera stream
the WebSocket endpoint runs. Loaded on first use (core/surface.py). Evidence clips are the
`clips` sub-feature.
"""

from typing import TYPE_CHECKING

from app.core.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.proctoring.clips.dependencies.clip_runtime import (
        ClipRuntime as ClipRuntime,
    )
    from app.features.proctoring.clips.dependencies.clip_runtime import (
        build_clip_runtime as build_clip_runtime,
    )
    from app.features.proctoring.clips.jobs.clip_worker import run_purge as run_purge
    from app.features.proctoring.clips.routes import router as clips_router
    from app.features.proctoring.clips.services import clip_hooks as clip_hooks
    from app.features.proctoring.clips.services import clip_service as clip_service
    from app.features.proctoring.controllers.camera_stream import open_live_exam as open_live_exam
    from app.features.proctoring.controllers.camera_stream import (
        stream_exam_frames as stream_exam_frames,
    )
    from app.features.proctoring.jobs import close_due_grace_windows as close_due_grace_windows
    from app.features.proctoring.jobs import end_overdue_exams as end_overdue_exams
    from app.features.proctoring.models import CameraToken as CameraToken
    from app.features.proctoring.models import ExamPreAttendance as ExamPreAttendance
    from app.features.proctoring.models import ExamSession as ExamSession
    from app.features.proctoring.models import ProctoringEvent as ProctoringEvent
    from app.features.proctoring.routes import router as router
    from app.features.proctoring.services import exam_service as exam_service
    from app.features.proctoring.services.live_exam_registry import (
        LiveExamRegistry as LiveExamRegistry,
    )

__all__ = [
    "CameraToken",
    "ClipRuntime",
    "ExamPreAttendance",
    "ExamSession",
    "LiveExamRegistry",
    "ProctoringEvent",
    "build_clip_runtime",
    "clip_hooks",
    "clip_service",
    "clips_router",
    "close_due_grace_windows",
    "end_overdue_exams",
    "exam_service",
    "open_live_exam",
    "router",
    "run_purge",
    "stream_exam_frames",
]

_P = "app.features.proctoring"

__getattr__ = lazy_exports(
    globals(),
    {
        "CameraToken": f"{_P}.models:CameraToken",
        "ClipRuntime": f"{_P}.clips.dependencies.clip_runtime:ClipRuntime",
        "ExamPreAttendance": f"{_P}.models:ExamPreAttendance",
        "ExamSession": f"{_P}.models:ExamSession",
        "LiveExamRegistry": f"{_P}.services.live_exam_registry:LiveExamRegistry",
        "ProctoringEvent": f"{_P}.models:ProctoringEvent",
        "build_clip_runtime": f"{_P}.clips.dependencies.clip_runtime:build_clip_runtime",
        "clip_hooks": f"{_P}.clips.services.clip_hooks",
        "clip_service": f"{_P}.clips.services.clip_service",
        "clips_router": f"{_P}.clips.routes:router",
        "close_due_grace_windows": f"{_P}.jobs:close_due_grace_windows",
        "end_overdue_exams": f"{_P}.jobs:end_overdue_exams",
        "exam_service": f"{_P}.services.exam_service",
        "open_live_exam": f"{_P}.controllers.camera_stream:open_live_exam",
        "router": f"{_P}.routes:router",
        "run_purge": f"{_P}.clips.jobs.clip_worker:run_purge",
        "stream_exam_frames": f"{_P}.controllers.camera_stream:stream_exam_frames",
    },
)
