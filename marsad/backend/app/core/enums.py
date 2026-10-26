"""Enumerations shared by models, services, and API schemas."""

from enum import StrEnum


class Role(StrEnum):
    DIRECTOR = "director"
    INSTRUCTOR = "instructor"
    STUDENT = "student"


class StudentStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class EnrollmentStatus(StrEnum):
    ENROLLED = "enrolled"
    DROPPED = "dropped"


class DayOfWeek(StrEnum):
    MONDAY = "Monday"
    TUESDAY = "Tuesday"
    WEDNESDAY = "Wednesday"
    THURSDAY = "Thursday"
    FRIDAY = "Friday"
    SATURDAY = "Saturday"
    SUNDAY = "Sunday"


class SyncStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"


class SessionSource(StrEnum):
    SCHEDULE = "schedule"
    ADHOC = "adhoc"


class AttendanceSessionStatus(StrEnum):
    ACTIVE = "active"
    ENDED = "ended"
    FINALIZED = "finalized"


class AttendanceStatus(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"


class AttendanceReviewStatus(StrEnum):
    UNREVIEWED = "unreviewed"
    CONFIRMED = "confirmed"
    OVERRIDDEN = "overridden"


class ExamStatus(StrEnum):
    PRE_ATTENDANCE = "pre_attendance"
    MONITORING = "monitoring"
    ENDED = "ended"


class PreAttendanceStatus(StrEnum):
    PENDING = "pending"
    PRESENT = "present"
    ABSENT = "absent"


class ProctoringEventType(StrEnum):
    FACE_NOT_VISIBLE = "face_not_visible"
    MULTIPLE_PERSONS = "multiple_persons"
    PHONE_DETECTED = "phone_detected"
    #: An instructor pressed "Flag incident": something the model cannot detect. No confidence.
    INSTRUCTOR_FLAG = "instructor_flag"


class ProctoringReviewStatus(StrEnum):
    UNREVIEWED = "unreviewed"
    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"


class ClipStatus(StrEnum):
    """An evidence clip's life: recorded and encoded, then kept until its retention runs out."""

    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"
    #: Deleted by the retention purge. The row stays so the history says what happened.
    EXPIRED = "expired"


class ClipScope(StrEnum):
    ZONE = "zone"
    FULL = "full"


class DropPromptStatus(StrEnum):
    PENDING = "pending"
    YES = "yes"
    NO = "no"
    SIS_FAILED = "sis_failed"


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
