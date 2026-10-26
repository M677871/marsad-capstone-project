"""The attendance feature's scheduled transition (plan §10, D-JOB-1).

An active session whose scheduled end time has passed stops taking frames, so a class the
instructor forgot to end does not keep recording people walking past the camera. Ending decides
nothing: absences are still the instructor's to finalize (D3). `app/ticker.py` runs this on
every tick.

Moved here from `workers/ticker.py` in refactor Step 4b, unchanged.
"""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AttendanceSessionStatus
from app.core.realtime.hub import EventHub
from app.features.attendance import live as live_attendance
from app.features.attendance import service as attendance_service
from app.features.attendance.live_state import LiveSessionRegistry
from app.features.attendance.models import AttendanceSession

logger = logging.getLogger("app.ticker")


async def end_overdue_sessions(
    session: AsyncSession,
    *,
    hub: EventHub,
    registry: LiveSessionRegistry,
    now: datetime,
) -> list[AttendanceSession]:
    """End every active session whose end time has passed. Returns the ones it ended."""
    overdue = (
        await session.scalars(
            select(AttendanceSession)
            .where(
                AttendanceSession.status == AttendanceSessionStatus.ACTIVE,
                AttendanceSession.end_time <= now,
            )
            # Two ticks, or a tick and the End button, must not both apply the transition.
            .with_for_update(skip_locked=True)
        )
    ).all()

    ended: list[AttendanceSession] = []
    for attendance in overdue:
        await attendance_service.end_session(session, attendance, now=now)
        ended.append(attendance)
    if ended:
        await session.commit()

    for attendance in ended:
        registry.close(attendance.id)
        live_attendance.publish_session_state(
            hub,
            attendance,
            present=await attendance_service.present_count(session, attendance),
            now=now,
        )
        logger.info(
            "ended attendance session %s automatically: its end time (%s) has passed",
            attendance.id,
            attendance.end_time.isoformat(),
        )
    return ended
