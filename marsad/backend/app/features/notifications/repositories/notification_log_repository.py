import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit.models import NotificationLog
from app.core.enums import NotificationStatus, Role
from app.core.identity.services.access import visible_sections
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course


async def visible_logs(
    session: AsyncSession,
    principal: Principal,
    *,
    course_id: uuid.UUID | None,
    status: NotificationStatus | None,
    limit: int,
) -> Sequence[NotificationLog]:
    statement = select(NotificationLog).order_by(NotificationLog.created_at.desc()).limit(limit)

    if principal.role is not Role.DIRECTOR:
        courses = select(visible_sections(principal).subquery().c.course_id)
        statement = statement.where(NotificationLog.related_course_id.in_(courses))
    else:
        courses = select(Course.id).where(Course.university_id == principal.university.id)
        statement = statement.where(NotificationLog.related_course_id.in_(courses))

    if course_id is not None:
        statement = statement.where(NotificationLog.related_course_id == course_id)
    if status is not None:
        statement = statement.where(NotificationLog.status == status)

    return (await session.scalars(statement)).all()
