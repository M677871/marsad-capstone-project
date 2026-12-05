from enum import StrEnum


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


class SessionSource(StrEnum):
    SCHEDULE = "schedule"
    ADHOC = "adhoc"
