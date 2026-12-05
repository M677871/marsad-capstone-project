import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.notifications.enums.notification_enums import NotificationStatus
from app.features.notifications.models.notification_log import NotificationLog
from app.features.notifications.repositories import notification_log_repository
from app.shared.middleware.authenticate import Principal


async def visible_logs(
    session: AsyncSession,
    principal: Principal,
    *,
    course_id: uuid.UUID | None,
    status: NotificationStatus | None,
    limit: int,
) -> Sequence[NotificationLog]:
    """The notices this person may see, newest first, failures included."""
    return await notification_log_repository.visible_logs(
        session, principal, course_id=course_id, status=status, limit=limit
    )
