"""Live attendance's rules: sessions and marks, the live recognition loop, the live registry."""

from app.features.attendance.services import (
    attendance_service,
    live_attendance_service,
    live_session_registry,
)

__all__ = ["attendance_service", "live_attendance_service", "live_session_registry"]
