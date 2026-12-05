from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.proctoring.clips.dependencies.clip_runtime import ClipRuntime as ClipRuntime
    from app.features.proctoring.clips.dependencies.clip_runtime import (
        build_clip_runtime as build_clip_runtime,
    )
    from app.features.proctoring.clips.enums.clip_enums import ClipScope as ClipScope
    from app.features.proctoring.clips.enums.clip_enums import ClipStatus as ClipStatus
    from app.features.proctoring.clips.jobs.clip_worker import run_purge as run_purge
    from app.features.proctoring.clips.models import ProctoringClip as ProctoringClip
    from app.features.proctoring.clips.models import ProctoringClipAccess as ProctoringClipAccess
    from app.features.proctoring.clips.routes import router as clips_router
    from app.features.proctoring.clips.services import clip_hooks as clip_hooks
    from app.features.proctoring.clips.services import clip_service as clip_service
    from app.features.proctoring.controllers.camera_stream import open_live_exam as open_live_exam
    from app.features.proctoring.controllers.camera_stream import (
        stream_exam_frames as stream_exam_frames,
    )
    from app.features.proctoring.enums.proctoring_enums import ExamStatus as ExamStatus
    from app.features.proctoring.enums.proctoring_enums import (
        PreAttendanceStatus as PreAttendanceStatus,
    )
    from app.features.proctoring.enums.proctoring_enums import (
        ProctoringEventType as ProctoringEventType,
    )
    from app.features.proctoring.enums.proctoring_enums import (
        ProctoringReviewStatus as ProctoringReviewStatus,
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
    "ClipScope",
    "ClipStatus",
    "ExamPreAttendance",
    "ExamSession",
    "ExamStatus",
    "LiveExamRegistry",
    "PreAttendanceStatus",
    "ProctoringClip",
    "ProctoringClipAccess",
    "ProctoringEvent",
    "ProctoringEventType",
    "ProctoringReviewStatus",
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

__getattr__ = lazy_exports(
    globals(),
    {
        "ProctoringClipAccess": "app.features.proctoring.clips.models:ProctoringClipAccess",
        "ProctoringClip": "app.features.proctoring.clips.models:ProctoringClip",
        "CameraToken": "app.features.proctoring.models:CameraToken",
        "ClipRuntime": "app.features.proctoring.clips.dependencies.clip_runtime:ClipRuntime",
        "ClipScope": "app.features.proctoring.clips.enums.clip_enums:ClipScope",
        "ClipStatus": "app.features.proctoring.clips.enums.clip_enums:ClipStatus",
        "ExamPreAttendance": "app.features.proctoring.models:ExamPreAttendance",
        "ExamSession": "app.features.proctoring.models:ExamSession",
        "ExamStatus": "app.features.proctoring.enums.proctoring_enums:ExamStatus",
        "LiveExamRegistry": "app.features.proctoring.services.live_exam_registry:LiveExamRegistry",
        "PreAttendanceStatus": "app.features.proctoring.enums.proctoring_enums:PreAttendanceStatus",
        "ProctoringEvent": "app.features.proctoring.models:ProctoringEvent",
        "ProctoringEventType": "app.features.proctoring.enums.proctoring_enums:ProctoringEventType",
        "ProctoringReviewStatus": (
            "app.features.proctoring.enums.proctoring_enums:ProctoringReviewStatus"
        ),
        "build_clip_runtime": (
            "app.features.proctoring.clips.dependencies.clip_runtime:build_clip_runtime"
        ),
        "clip_hooks": "app.features.proctoring.clips.services.clip_hooks",
        "clip_service": "app.features.proctoring.clips.services.clip_service",
        "clips_router": "app.features.proctoring.clips.routes:router",
        "close_due_grace_windows": "app.features.proctoring.jobs:close_due_grace_windows",
        "end_overdue_exams": "app.features.proctoring.jobs:end_overdue_exams",
        "exam_service": "app.features.proctoring.services.exam_service",
        "open_live_exam": "app.features.proctoring.controllers.camera_stream:open_live_exam",
        "router": "app.features.proctoring.routes:router",
        "run_purge": "app.features.proctoring.clips.jobs.clip_worker:run_purge",
        "stream_exam_frames": (
            "app.features.proctoring.controllers.camera_stream:stream_exam_frames"
        ),
    },
)
