"""Audit logs: every notification attempt and every manual/consequential human action."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import (
    NotificationChannel,
    NotificationStatus,
    NotificationType,
    RecipientType,
)
from app.core.orm import ACTOR_ID_LENGTH, Base, CreatedAtMixin, UUIDPrimaryKeyMixin, str_enum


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


class ManualOverrideLog(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "manual_override_log"
    __table_args__ = (Index("ix_manual_override_log_target", "target_record_id"),)

    performed_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))
    performed_by_role: Mapped[str] = mapped_column(String(32))
    action_type: Mapped[str] = mapped_column(String(64))
    target_record_id: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(Text)
    timestamp: Mapped[datetime] = mapped_column(server_default=func.now())
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
