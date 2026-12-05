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
    INSTRUCTOR_FLAG = "instructor_flag"


class ProctoringReviewStatus(StrEnum):
    UNREVIEWED = "unreviewed"
    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"
