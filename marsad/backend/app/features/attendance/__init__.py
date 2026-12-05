from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.attendance.controllers.camera_stream import (
        open_live_session as open_live_session,
    )
    from app.features.attendance.controllers.camera_stream import stream_frames as stream_frames
    from app.features.attendance.enums.attendance_enums import (
        AttendanceReviewStatus as AttendanceReviewStatus,
    )
    from app.features.attendance.enums.attendance_enums import (
        AttendanceSessionStatus as AttendanceSessionStatus,
    )
    from app.features.attendance.enums.attendance_enums import AttendanceStatus as AttendanceStatus
    from app.features.attendance.enums.attendance_enums import SessionSource as SessionSource
    from app.features.attendance.jobs import end_overdue_sessions as end_overdue_sessions
    from app.features.attendance.models import Attendance as Attendance
    from app.features.attendance.models import AttendanceSession as AttendanceSession
    from app.features.attendance.routes import router as router
    from app.features.attendance.services import attendance_service as attendance_service
    from app.features.attendance.services.live_session_registry import (
        LiveSessionRegistry as LiveSessionRegistry,
    )

__all__ = [
    "Attendance",
    "AttendanceReviewStatus",
    "AttendanceSession",
    "AttendanceSessionStatus",
    "AttendanceStatus",
    "LiveSessionRegistry",
    "SessionSource",
    "attendance_service",
    "end_overdue_sessions",
    "open_live_session",
    "router",
    "stream_frames",
]

__getattr__ = lazy_exports(
    globals(),
    {
        "Attendance": "app.features.attendance.models:Attendance",
        "AttendanceReviewStatus": (
            "app.features.attendance.enums.attendance_enums:AttendanceReviewStatus"
        ),
        "AttendanceSession": "app.features.attendance.models:AttendanceSession",
        "AttendanceSessionStatus": (
            "app.features.attendance.enums.attendance_enums:AttendanceSessionStatus"
        ),
        "AttendanceStatus": "app.features.attendance.enums.attendance_enums:AttendanceStatus",
        "LiveSessionRegistry": (
            "app.features.attendance.services.live_session_registry:LiveSessionRegistry"
        ),
        "SessionSource": "app.features.attendance.enums.attendance_enums:SessionSource",
        "attendance_service": "app.features.attendance.services.attendance_service",
        "end_overdue_sessions": "app.features.attendance.jobs:end_overdue_sessions",
        "open_live_session": "app.features.attendance.controllers.camera_stream:open_live_session",
        "router": "app.features.attendance.routes:router",
        "stream_frames": "app.features.attendance.controllers.camera_stream:stream_frames",
    },
)
