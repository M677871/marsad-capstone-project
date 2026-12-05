import uuid
from datetime import datetime

from app.features.notifications.enums.notification_enums import (
    NotificationChannel,
    NotificationStatus,
    NotificationType,
    RecipientType,
)
from app.shared.dto import APIModel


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
    # True when a person may send this notice again: it failed and its message was kept. Whether
    # the channel is set up is a separate check (GET /notifications/channels; the retry refuses).
    retryable: bool = False


class ChannelStatusResponse(APIModel):
    name: str
    configured: bool
    missing: str
