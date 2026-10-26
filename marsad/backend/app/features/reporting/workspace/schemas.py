"""Response shapes of the report workspace.

Every name starts with `Report` so none can collide with an existing OpenAPI component: FastAPI
renames *both* sides of a name clash, which would silently change a published schema.
"""

import uuid
from datetime import date, datetime
from typing import Literal

from app.core.schemas import APIModel


class ReportThresholds(APIModel):
    warning: int
    drop: int
    re_ask: int
    #: True when nobody configured this course and the spec's defaults apply.
    is_default: bool


class ReportSection(APIModel):
    id: uuid.UUID
    section_name: str


class ReportSections(APIModel):
    sections: list[ReportSection]


class ReportCell(APIModel):
    status: Literal["present", "absent"]
    #: An instructor changed this record (review_status = overridden).
    overridden: bool
    review_status: str
    marked_by: Literal["ai", "instructor"]
    marked_by_name: str | None
    confidence: float | None
    timestamp: datetime


class ReportEvent(APIModel):
    """A proctoring event: something flagged for an instructor to review, never a verdict."""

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


class ReportStudentRow(APIModel):
    student_id: uuid.UUID
    student_number: str
    name: str
    section_id: uuid.UUID
    section_name: str
    enrollment_status: str
    dropped_at: datetime | None
    sessions_attended: int
    #: The official count — the number §4.6 acted on (final_absence_counts), for the semester.
    absences: int
    occasions: int
    attendance_rate: float | None
    threshold_status: Literal["ok", "warning", "drop"]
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


class ReportStudentTable(APIModel):
    rows: list[ReportStudentRow]
    total: int
    page: int
    page_size: int
    thresholds: ReportThresholds


class ReportOverview(APIModel):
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
    thresholds: ReportThresholds


class ReportSessionColumn(APIModel):
    session_id: uuid.UUID
    session_date: date
    start_time: datetime
    end_time: datetime
    status: str
    #: Draft sessions are shown but count for nothing until an instructor finalizes them.
    finalized: bool
    source: str
    section_ids: list[uuid.UUID]
    section_names: list[str]


class ReportMatrixRow(APIModel):
    student: ReportStudentRow
    cells: list[ReportCell | None]
    in_session: list[bool]


class ReportMatrix(APIModel):
    sessions: list[ReportSessionColumn]
    rows: list[ReportMatrixRow]
    total: int
    page: int
    page_size: int
    thresholds: ReportThresholds


class ReportTimelineEntry(APIModel):
    session: ReportSessionColumn
    cell: ReportCell | None


class ReportPrompt(APIModel):
    id: uuid.UUID
    status: str
    absence_count: int
    created_at: datetime
    decided_at: datetime | None
    decided_by_name: str | None
    reason: str | None
    last_error: str | None


class ReportNotice(APIModel):
    id: uuid.UUID
    type: str
    channel: str
    status: str
    recipient_type: str
    created_at: datetime
    sent_at: datetime | None
    error: str | None


class ReportExamHistory(APIModel):
    exam_id: uuid.UUID
    start_time: datetime
    exam_status: str
    result: str
    first_detected_at: datetime | None
    confidence: float | None
    events: list[ReportEvent]


class ReportOverride(APIModel):
    id: uuid.UUID
    action_type: str
    timestamp: datetime
    performed_by_name: str | None
    performed_by_role: str
    reason: str | None
    session_id: uuid.UUID | None
    previous: str | None
    new: str | None


class ReportStudentDetail(APIModel):
    student: ReportStudentRow
    thresholds: ReportThresholds
    count_at_last_no: int | None
    timeline: list[ReportTimelineEntry]
    prompts: list[ReportPrompt]
    notifications: list[ReportNotice]
    exams: list[ReportExamHistory]
    overrides: list[ReportOverride]


class ReportExamRow(APIModel):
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


class ReportExamList(APIModel):
    rows: list[ReportExamRow]
    total: int
    page: int
    page_size: int


class ReportExamStudentRow(APIModel):
    student_id: uuid.UUID
    student_number: str
    name: str
    section_name: str
    result: str
    arrival: datetime | None
    confidence: float | None
    #: Never stored (seat zones live only in memory during an exam), so always null.
    seat_zone: str | None
    cameras: list[str]
    flag_count: int
    flag_types: list[str]
    unreviewed: int
    confirmed: int
    dismissed: int
    events: list[ReportEvent]


class ReportExamStudents(APIModel):
    exam: ReportExamRow
    #: Row counts per group: all, present, absent, flagged (the spec's three lists).
    groups: dict[str, int]
    #: Events the camera could not tie to a seat (D-REP-5).
    unattributed: list[ReportEvent]
    rows: list[ReportExamStudentRow]
    total: int
    page: int
    page_size: int


class ReportSessionRow(APIModel):
    session: ReportSessionColumn
    present: int
    absent: int
    started_by_name: str | None
    finalized_at: datetime | None
    finalized_by_name: str | None


class ReportSessionList(APIModel):
    rows: list[ReportSessionRow]
    total: int
    page: int
    page_size: int


class ReportSessionStudentRow(APIModel):
    student_id: uuid.UUID
    student_number: str
    name: str
    section_name: str
    cell: ReportCell | None


class ReportSessionDetail(APIModel):
    session: ReportSessionRow
    rows: list[ReportSessionStudentRow]
    total: int
    page: int
    page_size: int
