"""What each workspace view returns, and the few pure rules for reading a record.

Nothing here touches the database. The rules worth keeping in one place:

* **Who marked a record, and whether it was overridden — two different facts.** `marked_by` is
  `"ai"` or `"instructor:<sis user id>"` (D3). An instructor appears there both when they
  corrected a mark and when Finalize recorded somebody nobody had seen as absent. Only the first
  is an *override*, and the record says so itself: `review_status = overridden`. Finalize's
  absences are `confirmed`.
* **Threshold status** compares the official count (`final_absence_counts`) with the course's
  thresholds, `>=` exactly as §4.6 does (D-AUTO-7).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

from app.core.enums import AttendanceStatus

ThresholdStatus = Literal["ok", "warning", "drop"]
AI_ACTOR = "ai"
INSTRUCTOR_PREFIX = "instructor:"


@dataclass(frozen=True)
class Thresholds:
    warning: int
    drop: int
    re_ask: int
    #: True when nobody configured this course and the spec's defaults apply.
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


# -- shared pieces ----------------------------------------------------------------------------


@dataclass
class Cell:
    """One student's record in one session, as the matrix and the timelines show it."""

    status: AttendanceStatus
    #: An instructor changed this record (review_status = overridden).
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
    #: None for an instructor's own flag: a person's judgement has no model confidence.
    confidence: float | None
    review_status: str
    camera_id: str
    camera_label: str | None
    reviewed_by_name: str | None
    reviewed_at: datetime | None


# -- students -----------------------------------------------------------------------------------


@dataclass
class StudentRow:
    student_id: uuid.UUID
    student_number: str
    name: str
    section_id: uuid.UUID
    section_name: str
    enrollment_status: str
    dropped_at: datetime | None
    #: Present records in finalized sessions of this course this semester.
    sessions_attended: int
    #: The official count: `absence_automation.final_absence_counts`, lectures and exams.
    absences: int
    #: Settled lecture and exam records — the denominator of the rate (D-REP-3).
    occasions: int
    attendance_rate: float | None
    threshold_status: ThresholdStatus
    warning_sent_at: datetime | None
    #: The most recent drop prompt, if one was ever raised.
    drop_prompt_status: str | None
    drop_prompt_raised_at: datetime | None
    drop_decided_at: datetime | None
    drop_decided_by_name: str | None
    drop_prompts: int
    exam_absences: int
    flags: int
    flags_unreviewed: int
    #: The last time this student was recorded present (finalized sessions and settled exams).
    last_seen: datetime | None

    @property
    def search_text(self) -> str:
        return f"{self.name} {self.student_number} {self.section_name}"


# -- overview -----------------------------------------------------------------------------------


@dataclass
class Overview:
    students: int
    dropped_students: int
    sessions_finalized: int
    sessions_unfinalized: int
    exams: int
    #: Present records ÷ settled records in the finalized sessions this view covers.
    attendance_rate: float | None
    records_settled: int
    at_or_above_warning: int
    at_or_above_drop: int
    pending_drop_decisions: int
    failed_drop_decisions: int
    events_awaiting_review: int
    thresholds: Thresholds


# -- matrix -------------------------------------------------------------------------------------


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
    #: One entry per column, in column order; None where there is no record.
    cells: list[Cell | None]
    #: Per column: was this student's section part of that session at all.
    in_session: list[bool]


# -- student detail ------------------------------------------------------------------------------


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


# -- exams --------------------------------------------------------------------------------------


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
    #: Still running: the register is not settled, so the lists are not final (D-REP-7).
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
    #: present | absent | pending (the grace window has not closed).
    result: str
    arrival: datetime | None
    confidence: float | None
    #: Seat zones live only in memory while an exam runs and are never stored, so a report
    #: cannot show one. Kept as an explicit null rather than left out, so the gap is visible.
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


# -- sessions -----------------------------------------------------------------------------------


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
