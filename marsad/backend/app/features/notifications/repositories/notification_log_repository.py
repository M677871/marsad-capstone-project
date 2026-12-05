import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import Select, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.notifications.enums.notification_enums import NotificationStatus, RecipientType
from app.features.notifications.models.notification_log import NotificationLog
from app.features.reference import Course, Instructor, Student
from app.shared.middleware.authenticate import Principal, Role
from app.shared.middleware.authorize import visible_sections


def _in_scope(statement: Select[Any], principal: Principal) -> Select[Any]:
    """Directors see their university's notices; instructors, those of the courses they teach."""
    if principal.role is not Role.DIRECTOR:
        courses = select(visible_sections(principal).subquery().c.course_id)
    else:
        courses = select(Course.id).where(Course.university_id == principal.university.id)
    return statement.where(NotificationLog.related_course_id.in_(courses))


async def visible_logs(
    session: AsyncSession,
    principal: Principal,
    *,
    course_id: uuid.UUID | None,
    status: NotificationStatus | None,
    limit: int,
) -> Sequence[NotificationLog]:
    statement = _in_scope(
        select(NotificationLog).order_by(NotificationLog.created_at.desc()).limit(limit), principal
    )
    if course_id is not None:
        statement = statement.where(NotificationLog.related_course_id == course_id)
    if status is not None:
        statement = statement.where(NotificationLog.status == status)

    return (await session.scalars(statement)).all()


async def visible_log(
    session: AsyncSession, principal: Principal, log_id: uuid.UUID
) -> NotificationLog | None:
    """One notice, only if this person may see it (anything else is simply not found)."""
    statement = _in_scope(select(NotificationLog).where(NotificationLog.id == log_id), principal)
    row: NotificationLog | None = await session.scalar(statement)
    return row


async def by_dedupe_key(session: AsyncSession, key: str) -> NotificationLog | None:
    row: NotificationLog | None = await session.scalar(
        select(NotificationLog).where(NotificationLog.dedupe_key == key)
    )
    return row


async def get(session: AsyncSession, log_id: uuid.UUID) -> NotificationLog | None:
    return await session.get(NotificationLog, log_id)


def add(session: AsyncSession, row: NotificationLog) -> None:
    session.add(row)


async def flush(session: AsyncSession) -> None:
    await session.flush()


async def refresh(session: AsyncSession, row: NotificationLog) -> None:
    await session.refresh(row)


async def recipient(
    session: AsyncSession, recipient_type: RecipientType, recipient_id: uuid.UUID
) -> Student | Instructor | None:
    """The person as the SIS describes them now (the last sync), with today's address."""
    model = Student if recipient_type is RecipientType.STUDENT else Instructor
    return await session.get(model, recipient_id)


async def claim_failed(session: AsyncSession, log_id: uuid.UUID, *, recipient_address: str) -> bool:
    """Move a `failed` notice back to `pending` for one more attempt.

    The status check is part of the UPDATE, so two retries at once cannot both send: only the one
    that finds the row still `failed` claims it.
    """
    claimed = await session.scalar(
        update(NotificationLog)
        .where(NotificationLog.id == log_id, NotificationLog.status == NotificationStatus.FAILED)
        .values(status=NotificationStatus.PENDING, error=None, recipient_address=recipient_address)
        .returning(NotificationLog.id)
        .execution_options(synchronize_session=False)
    )
    return claimed is not None
