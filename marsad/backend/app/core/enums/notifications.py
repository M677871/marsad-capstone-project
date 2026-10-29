"""Notifications and their recipients."""

from enum import StrEnum


class NotificationChannel(StrEnum):
    EMAIL = "email"
    WHATSAPP = "whatsapp"


class NotificationType(StrEnum):
    ABSENCE_WARNING = "absence_warning"
    DROP_REMINDER = "drop_reminder"
    EXAM_ABSENCE = "exam_absence"


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


class RecipientType(StrEnum):
    STUDENT = "student"
    INSTRUCTOR = "instructor"
