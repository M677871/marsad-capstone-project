"""Who did what: the names behind audit columns, the notices sent, the manual actions."""

from __future__ import annotations

import uuid
from collections.abc import Collection, Iterable
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit.models import ManualOverrideLog, NotificationLog
from app.core.reference.models.people import Instructor

if TYPE_CHECKING:
    from app.features.reporting.workspace.services.report_filters import ReportScope


async def actor_names(
    session: AsyncSession, university_id: uuid.UUID, sis_user_ids: Iterable[str | None]
) -> dict[str, str]:
    """Names for the SIS user ids that appear in audit columns. Directors have no local row (the
    SIS exposes no director list), so they are absent here and shown by role instead."""
    wanted = {user_id for user_id in sis_user_ids if user_id}
    if not wanted:
        return {}
    rows = await session.execute(
        select(Instructor.sis_user_id, Instructor.name).where(
            Instructor.university_id == university_id, Instructor.sis_user_id.in_(wanted)
        )
    )
    return dict(rows.tuples().all())


async def notifications_for(
    session: AsyncSession, scope: ReportScope, student_id: uuid.UUID
) -> list[NotificationLog]:
    """Every notice about this student in this course this semester — theirs and the copy their
    instructor received — newest last, failures included."""
    start, end = scope.semester_window
    rows = await session.scalars(
        select(NotificationLog)
        .where(
            NotificationLog.related_student_id == student_id,
            NotificationLog.related_course_id == scope.course.id,
            NotificationLog.created_at >= start,
            NotificationLog.created_at < end,
        )
        .order_by(NotificationLog.created_at)
    )
    return list(rows.all())


async def overrides_for(
    session: AsyncSession,
    student_id: uuid.UUID,
    *,
    session_ids: Collection[uuid.UUID],
    prompt_ids: Collection[uuid.UUID],
) -> list[ManualOverrideLog]:
    """Manual actions about this student in this course: attendance overrides in its sessions,
    and drop decisions on its prompts, oldest first."""
    rows = await session.scalars(
        select(ManualOverrideLog)
        .where(ManualOverrideLog.details["student_id"].as_string() == str(student_id))
        .order_by(ManualOverrideLog.timestamp)
    )
    sessions = {str(session_id) for session_id in session_ids}
    prompts = {str(prompt_id) for prompt_id in prompt_ids}
    return [
        entry
        for entry in rows
        if entry.target_record_id in prompts or entry.details.get("session_id") in sessions
    ]
