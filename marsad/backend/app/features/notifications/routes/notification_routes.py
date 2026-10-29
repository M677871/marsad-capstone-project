"""The notifications log and channel status: read-only (spec §4.6).

Nothing here sends anything. Notices are queued by the features whose decisions produce them and
delivered by `app.core.notifications`; this module only shows what happened, failures included.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.core.dependencies import DBSession, TeachingUser, get_channels
from app.core.enums import NotificationStatus
from app.features.notifications.dto import ChannelStatusResponse, NotificationResponse
from app.features.notifications.repositories import notification_log_repository

# The tag stays "automation": these routes were published under it, and the API contract
# (operation tags included) does not change in this refactor.
router = APIRouter(tags=["automation"])


# -- the notifications log ------------------------------------------------------------------------


@router.get("/notifications", response_model=list[NotificationResponse])
async def list_notifications(
    principal: TeachingUser,
    session: DBSession,
    course_id: Annotated[uuid.UUID | None, Query()] = None,
    status: Annotated[NotificationStatus | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[NotificationResponse]:
    """Every notification attempt, including the failures — that is the point of the log."""
    rows = await notification_log_repository.visible_logs(
        session, principal, course_id=course_id, status=status, limit=limit
    )
    return [NotificationResponse.model_validate(row) for row in rows]


@router.get("/notifications/channels", response_model=list[ChannelStatusResponse])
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
