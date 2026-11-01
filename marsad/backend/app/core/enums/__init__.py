"""Enumerations shared by models, services, and API schemas, one module per area."""

from app.core.enums.academic import DayOfWeek, EnrollmentStatus, SessionSource
from app.core.enums.attendance import (
    AttendanceReviewStatus,
    AttendanceSessionStatus,
    AttendanceStatus,
)
from app.core.enums.automation import DropPromptStatus
from app.core.enums.identity import Role, StudentStatus
from app.core.enums.notifications import (
    NotificationChannel,
    NotificationStatus,
    NotificationType,
    RecipientType,
)
from app.core.enums.proctoring import (
    ClipScope,
    ClipStatus,
    ExamStatus,
    PreAttendanceStatus,
    ProctoringEventType,
    ProctoringReviewStatus,
)
from app.core.enums.sync import SyncStatus

__all__ = [
    "AttendanceReviewStatus",
    "AttendanceSessionStatus",
    "AttendanceStatus",
    "ClipScope",
    "ClipStatus",
    "DayOfWeek",
    "DropPromptStatus",
    "EnrollmentStatus",
    "ExamStatus",
    "NotificationChannel",
    "NotificationStatus",
    "NotificationType",
    "PreAttendanceStatus",
    "ProctoringEventType",
    "ProctoringReviewStatus",
    "RecipientType",
    "Role",
    "SessionSource",
    "StudentStatus",
    "SyncStatus",
]
