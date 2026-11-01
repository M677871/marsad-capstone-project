"""Live attendance (spec §4.4, D3): start, watch, end, review, finalize.

What other code may use: the router, the two tables, the attendance service (rosters, counts,
visible sections), the live registry, the ticker's job, and the camera stream the WebSocket
endpoint runs. Loaded on first use (core/surface.py): attendance and absence automation use each
other.
"""

from typing import TYPE_CHECKING

from app.core.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.attendance.controllers.camera_stream import (
        open_live_session as open_live_session,
    )
    from app.features.attendance.controllers.camera_stream import stream_frames as stream_frames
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
    "AttendanceSession",
    "LiveSessionRegistry",
    "attendance_service",
    "end_overdue_sessions",
    "open_live_session",
    "router",
    "stream_frames",
]

_P = "app.features.attendance"

__getattr__ = lazy_exports(
    globals(),
    {
        "Attendance": f"{_P}.models:Attendance",
        "AttendanceSession": f"{_P}.models:AttendanceSession",
        "LiveSessionRegistry": f"{_P}.services.live_session_registry:LiveSessionRegistry",
        "attendance_service": f"{_P}.services.attendance_service",
        "end_overdue_sessions": f"{_P}.jobs:end_overdue_sessions",
        "open_live_session": f"{_P}.controllers.camera_stream:open_live_session",
        "router": f"{_P}.routes:router",
        "stream_frames": f"{_P}.controllers.camera_stream:stream_frames",
    },
)
