"""Every notification attempt: one row per (recipient, channel)."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, str_enum
from app.core.enums import (
    NotificationChannel,
    NotificationStatus,
    NotificationType,
    RecipientType,
)


class NotificationLog(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One row per (recipient, channel) attempt. `dedupe_key` enforces exactly-once delivery;
    a missing credential or recipient address is recorded as `failed`, never as `sent`."""

    __tablename__ = "notifications_log"
    __table_args__ = (
        Index("ix_notifications_log_course_created", "related_course_id", "created_at"),
    )

    recipient_type: Mapped[RecipientType] = mapped_column(str_enum(RecipientType, "recipient_type"))
    recipient_id: Mapped[uuid.UUID]
    recipient_address: Mapped[str | None] = mapped_column(String(320))
    channel: Mapped[NotificationChannel] = mapped_column(
        str_enum(NotificationChannel, "notification_channel")
    )
    type: Mapped[NotificationType] = mapped_column(str_enum(NotificationType, "notification_type"))
    status: Mapped[NotificationStatus] = mapped_column(
        str_enum(NotificationStatus, "notification_status"), default=NotificationStatus.PENDING
    )
    error: Mapped[str | None] = mapped_column(Text)
    dedupe_key: Mapped[str] = mapped_column(String(255), unique=True)
    related_course_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT")
    )
    related_student_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT")
    )
    sent_at: Mapped[datetime | None]
