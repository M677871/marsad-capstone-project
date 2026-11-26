import uuid
from datetime import datetime

from app.core.dto import APIModel
from app.core.enums import NotificationChannel, NotificationStatus, NotificationType, RecipientType


class NotificationResponse(APIModel):
    id: uuid.UUID
    type: NotificationType
    channel: NotificationChannel
    status: NotificationStatus
    recipient_type: RecipientType
    recipient_address: str | None
    error: str | None
    related_student_id: uuid.UUID | None
    related_course_id: uuid.UUID | None
    created_at: datetime
    sent_at: datetime | None


class ChannelStatusResponse(APIModel):
    name: str
    configured: bool
    missing: str
