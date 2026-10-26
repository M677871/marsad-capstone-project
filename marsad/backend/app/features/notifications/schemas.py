"""The notifications log and channel status, as the API shows them (spec §4.6)."""

import uuid
from datetime import datetime

from app.core.enums import NotificationChannel, NotificationStatus, NotificationType, RecipientType
from app.core.schemas import APIModel


class NotificationResponse(APIModel):
    id: uuid.UUID
    type: NotificationType
    channel: NotificationChannel
    status: NotificationStatus
    recipient_type: RecipientType
    recipient_address: str | None
    #: Set on failure, and worded so the reader knows what to fix.
    error: str | None
    related_student_id: uuid.UUID | None
    related_course_id: uuid.UUID | None
    created_at: datetime
    sent_at: datetime | None


class ChannelStatusResponse(APIModel):
    name: str
    configured: bool
    #: Which settings are missing, named exactly. Empty when the channel is ready.
    missing: str
