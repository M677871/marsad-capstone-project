from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

from app.features.attendance import AttendanceStatus

ThresholdStatus = Literal["ok", "warning", "drop"]
AI_ACTOR = "ai"
INSTRUCTOR_PREFIX = "instructor:"


@dataclass(frozen=True)
class Thresholds:
    warning: int
    drop: int
    re_ask: int
    is_default: bool


def threshold_status(absences: int, thresholds: Thresholds) -> ThresholdStatus:
    if absences >= thresholds.drop:
        return "drop"
    if absences >= thresholds.warning:
        return "warning"
    return "ok"


def marker(marked_by: str) -> tuple[Literal["ai", "instructor"], str | None]:
    """Who set a record: the model, or an instructor (with their SIS user id)."""
    if marked_by.startswith(INSTRUCTOR_PREFIX):
        return "instructor", marked_by.removeprefix(INSTRUCTOR_PREFIX)
    return "ai", None


def rate(attended: int, occasions: int) -> float | None:
    """A share of the student's own settled records (D-REP-3); None when there are none."""
    return round(attended / occasions, 4) if occasions else None


@dataclass
class Cell:
    """One student's record in one session, as the matrix and the timelines show it."""

    status: AttendanceStatus
    overridden: bool
    review_status: str
    marked_by: Literal["ai", "instructor"]
    marked_by_name: str | None
    confidence: float | None
    timestamp: datetime


@dataclass
class EventEntry:
    """A proctoring event: a flag for review, never a verdict."""

    id: uuid.UUID
    event_type: str
    timestamp: datetime
    ended_at: datetime | None
    confidence: float | None
    review_status: str
    camera_id: str
    camera_label: str | None
    reviewed_by_name: str | None
    reviewed_at: datetime | None


@dataclass
class StudentRow:
    student_id: uuid.UUID
    student_number: str
    name: str
    section_id: uuid.UUID
    section_name: str
    enrollment_status: str
    dropped_at: datetime | None
    sessions_attended: int
    absences: int
    occasions: int
    attendance_rate: float | None
    threshold_status: ThresholdStatus
    warning_sent_at: datetime | None
    drop_prompt_status: str | None
    drop_prompt_raised_at: datetime | None
    drop_decided_at: datetime | None
    drop_decided_by_name: str | None
    drop_prompts: int
    exam_absences: int
    flags: int
    flags_unreviewed: int
    last_seen: datetime | None

    @property
    def search_text(self) -> str:
        return f"{self.name} {self.student_number} {self.section_name}"


@dataclass
class Overview:
    students: int
    dropped_students: int
    sessions_finalized: int
    sessions_unfinalized: int
    exams: int
    attendance_rate: float | None
    records_settled: int
    at_or_above_warning: int
    at_or_above_drop: int
    pending_drop_decisions: int
    failed_drop_decisions: int
    events_awaiting_review: int
    thresholds: Thresholds


@dataclass
class SessionColumn:
    session_id: uuid.UUID
    session_date: date
    start_time: datetime
    end_time: datetime
    status: str
    finalized: bool
    source: str
    section_ids: list[uuid.UUID]
    section_names: list[str]


@dataclass
class MatrixRow:
    student: StudentRow
    cells: list[Cell | None]
    in_session: list[bool]


@dataclass
class TimelineEntry:
    session: SessionColumn
    cell: Cell | None


@dataclass
class PromptEntry:
    id: uuid.UUID
    status: str
    absence_count: int
    created_at: datetime
    decided_at: datetime | None
    decided_by_name: str | None
    reason: str | None
    last_error: str | None


@dataclass
class NotificationEntry:
    id: uuid.UUID
    type: str
    channel: str
    status: str
    recipient_type: str
    created_at: datetime
    sent_at: datetime | None
    error: str | None


@dataclass
class ExamHistoryEntry:
    exam_id: uuid.UUID
    start_time: datetime
    exam_status: str
    result: str
    first_detected_at: datetime | None
    confidence: float | None
    events: list[EventEntry] = field(default_factory=list)


@dataclass
class OverrideEntry:
    id: uuid.UUID
    action_type: str
    timestamp: datetime
    performed_by_name: str | None
    performed_by_role: str
    reason: str | None
    session_id: uuid.UUID | None
    previous: str | None
    new: str | None


@dataclass
class StudentDetail:
    student: StudentRow
    thresholds: Thresholds
    count_at_last_no: int | None
    timeline: list[TimelineEntry]
    prompts: list[PromptEntry]
    notifications: list[NotificationEntry]
    exams: list[ExamHistoryEntry]
    overrides: list[OverrideEntry]


@dataclass
class ExamRow:
    exam_id: uuid.UUID
    start_time: datetime
    scheduled_end: datetime
    ended_at: datetime | None
    status: str
    section_names: list[str]
    roster: int
    present: int
    absent: int
    pending: int
    flagged_students: int
    events: int
    events_unreviewed: int
    provisional: bool

    @property
    def search_text(self) -> str:
        return f"{' '.join(self.section_names)} {self.status}"


@dataclass
class ExamStudentRow:
    student_id: uuid.UUID
    student_number: str
    name: str
    section_name: str
    result: str
    arrival: datetime | None
    confidence: float | None
    seat_zone: str | None
    cameras: list[str]
    flag_count: int
    flag_types: list[str]
    unreviewed: int
    confirmed: int
    dismissed: int
    events: list[EventEntry]

    @property
    def search_text(self) -> str:
        return f"{self.name} {self.student_number} {self.section_name}"


@dataclass
class ExamStudents:
    exam: ExamRow
    groups: dict[str, int]
    unattributed: list[EventEntry]


@dataclass
class SessionRow:
    session: SessionColumn
    present: int
    absent: int
    started_by_name: str | None
    finalized_at: datetime | None
    finalized_by_name: str | None

    @property
    def search_text(self) -> str:
        return f"{' '.join(self.session.section_names)} {self.session.status} {self.session.source}"


@dataclass
class SessionStudentRow:
    student_id: uuid.UUID
    student_number: str
    name: str
    section_name: str
    cell: Cell | None

    @property
    def search_text(self) -> str:
        return f"{self.name} {self.student_number} {self.section_name}"
