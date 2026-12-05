import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.features.notifications.enums.notification_enums import (
    NotificationChannel,
    NotificationStatus,
    NotificationType,
    RecipientType,
)
from app.shared.database import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, str_enum


class NotificationLog(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One row per (recipient, channel) attempt."""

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
    # The exact message, kept so a failed notice can be retried word for word (a warning letter
    # states the count at the moment it fired). NULL on rows written before 2026-11-30.
    subject: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str | None] = mapped_column(Text)
