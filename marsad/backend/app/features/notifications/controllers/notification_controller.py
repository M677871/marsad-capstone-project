import uuid
from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.notifications.dependencies.notification_dependencies import get_channels
from app.features.notifications.dto import ChannelStatusResponse, NotificationResponse
from app.features.notifications.enums.notification_enums import NotificationStatus
from app.features.notifications.models.notification_log import NotificationLog
from app.features.notifications.services import notification_log_service, retry_service
from app.shared.dependencies import DBSession, get_sessionmaker
from app.shared.middleware.authorize import TeachingUser


def _response(row: NotificationLog) -> NotificationResponse:
    response = NotificationResponse.model_validate(row)
    response.retryable = (
        row.status is NotificationStatus.FAILED and row.subject is not None and row.body is not None
    )
    return response


async def list_notifications(
    principal: TeachingUser,
    session: DBSession,
    course_id: Annotated[uuid.UUID | None, Query()] = None,
    status: Annotated[NotificationStatus | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[NotificationResponse]:
    """Every notification attempt, including the failures — that is the point of the log."""
    rows = await notification_log_service.visible_logs(
        session, principal, course_id=course_id, status=status, limit=limit
    )
    return [_response(row) for row in rows]


async def channel_status(principal: TeachingUser, request: Request) -> list[ChannelStatusResponse]:
    """Whether email and WhatsApp can actually send, and what is missing if not."""
    return [
        ChannelStatusResponse(
            name=channel.name,
            configured=channel.configured,
            missing="" if channel.configured else channel.missing(),
        )
        for channel in get_channels(request)
    ]


async def retry_notification(
    notification_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    sessionmaker: Annotated[async_sessionmaker[AsyncSession], Depends(get_sessionmaker)],
) -> NotificationResponse:
    """Send a failed notice once more and answer with what actually happened."""
    row = await retry_service.retry(
        session,
        principal,
        notification_id,
        sessionmaker=sessionmaker,
        channels=get_channels(request),
    )
    return _response(row)
