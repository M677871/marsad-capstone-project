from __future__ import annotations

import uuid
from collections.abc import Collection, Sequence
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.attendance.enums.attendance_enums import AttendanceSessionStatus
from app.features.attendance.models import AttendanceSession
from app.features.reference import Course
from app.features.scheduling import ScheduledSession
from app.shared.middleware.authenticate import Principal, Role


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


async def finalized_session_for(
    session: AsyncSession, *, scheduled: ScheduledSession, university_id: uuid.UUID
) -> AttendanceSession | None:
    """The finalized session of this meeting, if its register is already closed."""
    statement = (
        select(AttendanceSession)
        .where(
            AttendanceSession.university_id == university_id,
            AttendanceSession.course_id == scheduled.course_id,
            AttendanceSession.session_date == scheduled.session_date,
            AttendanceSession.start_time == scheduled.starts_at,
            AttendanceSession.status == AttendanceSessionStatus.FINALIZED,
        )
        .limit(1)
    )
    found: AttendanceSession | None = await session.scalar(statement)
    return found


async def lock_meeting(session: AsyncSession, *, course_id: uuid.UUID) -> None:
    """Row-lock the course until commit, so two starts of its meetings at once queue up."""
    await session.execute(select(Course.id).where(Course.id == course_id).with_for_update())


async def sessions_on_days(
    session: AsyncSession, *, university_id: uuid.UUID, days: Collection[date]
) -> Sequence[AttendanceSession]:
    """Every attendance session of these days in this university, oldest first."""
    return (
        await session.scalars(
            select(AttendanceSession)
            .where(
                AttendanceSession.university_id == university_id,
                AttendanceSession.session_date.in_(list(days)),
            )
            .order_by(AttendanceSession.created_at)
        )
    ).all()


async def awaiting_finalization(
    session: AsyncSession, principal: Principal
) -> Sequence[AttendanceSession]:
    """Ended sessions the caller still has to finalize."""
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
            .with_for_update(skip_locked=True)
        )
    ).all()


def add(session: AsyncSession, attendance: AttendanceSession) -> None:
    session.add(attendance)


async def flush(session: AsyncSession) -> None:
    await session.flush()
