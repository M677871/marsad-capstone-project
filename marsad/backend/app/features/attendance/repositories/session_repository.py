"""Attendance sessions: finding, listing, locking and saving them."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AttendanceSessionStatus, Role
from app.core.identity.services.principal import Principal
from app.features.attendance.models import AttendanceSession
from app.features.scheduling import ScheduledSession


async def get(session: AsyncSession, session_id: uuid.UUID) -> AttendanceSession | None:
    return await session.get(AttendanceSession, session_id)


async def active_session_for(
    session: AsyncSession, *, scheduled: ScheduledSession, university_id: uuid.UUID
) -> AttendanceSession | None:
    """The session already started for this scheduled slot, if any (starting twice is a no-op)."""
    statement = select(AttendanceSession).where(
        AttendanceSession.university_id == university_id,
        AttendanceSession.course_id == scheduled.course_id,
        AttendanceSession.session_date == scheduled.session_date,
        AttendanceSession.start_time == scheduled.starts_at,
        AttendanceSession.status != AttendanceSessionStatus.FINALIZED,
    )
    found: AttendanceSession | None = await session.scalar(statement)
    return found


async def awaiting_finalization(
    session: AsyncSession, principal: Principal
) -> Sequence[AttendanceSession]:
    """Ended sessions the caller still has to finalize.

    Spec §4.11 D keeps these off the dashboard: they are over, so they are listed on the
    Attendance page instead, where the instructor can review and finalize them.
    """
    statement = (
        select(AttendanceSession)
        .where(
            AttendanceSession.university_id == principal.university.id,
            AttendanceSession.status == AttendanceSessionStatus.ENDED,
        )
        .order_by(AttendanceSession.end_time.desc())
    )
    if principal.role is Role.INSTRUCTOR and principal.instructor is not None:
        statement = statement.where(AttendanceSession.instructor_id == principal.instructor.id)
    return (await session.scalars(statement)).all()


async def overdue_for_update(
    session: AsyncSession, *, now: datetime
) -> Sequence[AttendanceSession]:
    """Active sessions whose end time has passed, row-locked (skipping ones already locked)."""
    return (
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


def add(session: AsyncSession, attendance: AttendanceSession) -> None:
    session.add(attendance)


async def flush(session: AsyncSession) -> None:
    await session.flush()
