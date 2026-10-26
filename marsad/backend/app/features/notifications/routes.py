"""The notifications log and channel status: read-only (spec §4.6).

Nothing here sends anything. Notices are queued by the features whose decisions produce them and
delivered by `app.core.notifications`; this module only shows what happened, failures included.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request
from sqlalchemy import select

from app.core.audit.models import NotificationLog
from app.core.deps import DBSession, TeachingUser
from app.core.enums import NotificationStatus, Role
from app.core.identity.access import visible_sections
from app.core.notifications.channels import Channels
from app.core.reference.academic import Course
from app.features.notifications.schemas import ChannelStatusResponse, NotificationResponse

# The tag stays "automation": these routes were published under it, and the API contract
# (operation tags included) does not change in this refactor.
router = APIRouter(tags=["automation"])


def _channels(request: Request) -> Channels:
    channels: Channels = request.app.state.channels
    return channels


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
    statement = select(NotificationLog).order_by(NotificationLog.created_at.desc()).limit(limit)

    if principal.role is not Role.DIRECTOR:
        # An instructor sees notices about their own courses only.
        courses = select(visible_sections(principal).subquery().c.course_id)
        statement = statement.where(NotificationLog.related_course_id.in_(courses))
    else:
        courses = select(Course.id).where(Course.university_id == principal.university.id)
        statement = statement.where(NotificationLog.related_course_id.in_(courses))

    if course_id is not None:
        statement = statement.where(NotificationLog.related_course_id == course_id)
    if status is not None:
        statement = statement.where(NotificationLog.status == status)

    rows = (await session.scalars(statement)).all()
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
        for channel in _channels(request)
    ]
