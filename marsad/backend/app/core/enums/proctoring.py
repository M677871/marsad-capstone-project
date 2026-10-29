"""Exams, proctoring events and evidence clips."""

from enum import StrEnum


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
