"""Scheduling: today's sessions, attendance auto-detection and extra sessions (spec §4.11).

What other code may use: the router, the table, and the detection that attendance builds on.
Loaded on first use (core/surface.py), like every feature's surface.
"""

from typing import TYPE_CHECKING

from app.core.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.scheduling.models import AdhocAttendanceSession as AdhocAttendanceSession
    from app.features.scheduling.routes import router as router
    from app.features.scheduling.services import ScheduledSession as ScheduledSession
    from app.features.scheduling.services import current_session as current_session
    from app.features.scheduling.services import todays_sessions as todays_sessions

__all__ = [
    "AdhocAttendanceSession",
    "ScheduledSession",
    "current_session",
    "router",
    "todays_sessions",
]

__getattr__ = lazy_exports(
    globals(),
    {
        "AdhocAttendanceSession": "app.features.scheduling.models:AdhocAttendanceSession",
        "ScheduledSession": "app.features.scheduling.services:ScheduledSession",
        "current_session": "app.features.scheduling.services:current_session",
        "router": "app.features.scheduling.routes:router",
        "todays_sessions": "app.features.scheduling.services:todays_sessions",
    },
)
