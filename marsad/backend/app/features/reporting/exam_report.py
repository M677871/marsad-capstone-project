"""Spec §4.7 A: the post-exam report. Moved verbatim from `services/reporting_service.py`
(docs/ARCHITECTURE_REFACTOR.md R6); the rules every report follows are in `service.py`."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    PreAttendanceStatus,
)
from app.core.identity.principal import Principal
from app.core.reference.people import Student
from app.features.proctoring import service as exam_service
from app.features.proctoring.models import ExamPreAttendance, ExamSession, ProctoringEvent

# -- scoping ------------------------------------------------------------------------------------
from app.features.reporting.scope import (
    _visible_section_ids,
)

# -- A. the post-exam report (spec §4.7 A) --------------------------------------------------------


@dataclass
class ExamAttendee:
    student_id: uuid.UUID
    name: str
    student_number: str
    section_id: uuid.UUID
    course_id: uuid.UUID
    #: Set for the present; the spec asks for the detected timestamp beside each name.
    first_detected_at: object | None = None
    confidence: float | None = None


@dataclass
class FlaggedEvent:
    id: uuid.UUID
    event_type: str
    timestamp: object
    #: None for an instructor's own flag: a person's judgement has no model confidence.
    confidence: float | None
    review_status: str
    camera_id: str
    ended_at: object | None


@dataclass
class FlaggedStudent:
    student_id: uuid.UUID | None
    name: str | None
    student_number: str | None
    events: list[FlaggedEvent] = field(default_factory=list)


@dataclass
class ExamReport:
    """Spec §4.7 A: exactly three lists, plus the events nobody could be tied to."""

    exam: ExamSession
    present: list[ExamAttendee] = field(default_factory=list)
    absent: list[ExamAttendee] = field(default_factory=list)
    flagged: list[FlaggedStudent] = field(default_factory=list)
    #: Detections that fit no seat zone (Phase 8 stores them with `student_id = null`). They are
    #: kept in their own group rather than dropped: the camera really saw something, and a
    #: report that silently discards it would be the one place nobody ever finds out (D-REP-5).
    unattributed: list[FlaggedEvent] = field(default_factory=list)
    #: True while the exam is still running. The report is readable then — it is a live query —
    #: but the register is not final yet, and the UI says so rather than implying it is.
    provisional: bool = False


async def exam_report(
    session: AsyncSession, principal: Principal, exam_id: uuid.UUID
) -> ExamReport:
    """The report for one exam. Reuses Phase 8's own access check, so an exam a caller cannot
    open on the proctoring page is not readable through reporting either."""
    exam = await exam_service.load_for(session, principal, exam_id)

    rows = (
        await session.execute(
            select(ExamPreAttendance, Student)
            .join(Student, Student.id == ExamPreAttendance.student_id)
            .where(
                ExamPreAttendance.exam_session_id == exam.id,
                ExamPreAttendance.section_id.in_(_visible_section_ids(principal)),
            )
            .order_by(Student.name)
        )
    ).all()

    report = ExamReport(exam=exam, provisional=exam.ended_at is None)
    for row, student in rows:
        attendee = ExamAttendee(
            student_id=student.id,
            name=student.name,
            student_number=student.student_number,
            section_id=row.section_id,
            course_id=row.course_id,
            first_detected_at=row.first_detected_at,
            confidence=row.confidence,
        )
        if row.status is PreAttendanceStatus.PRESENT:
            report.present.append(attendee)
        elif row.status is PreAttendanceStatus.ABSENT:
            report.absent.append(attendee)
        # `pending` means the grace window has not closed. Neither list is true of them yet, so
        # they appear in neither — the counts on the exam page are where "still pending" lives.

    events = (
        await session.execute(
            select(ProctoringEvent, Student)
            .outerjoin(Student, Student.id == ProctoringEvent.student_id)
            .where(ProctoringEvent.exam_session_id == exam.id)
            .order_by(ProctoringEvent.timestamp)
        )
    ).all()

    visible_students = {attendee.student_id for attendee in report.present + report.absent}
    by_student: dict[uuid.UUID, FlaggedStudent] = {}
    for event, student in events:
        flagged = FlaggedEvent(
            id=event.id,
            event_type=event.event_type.value,
            timestamp=event.timestamp,
            confidence=event.confidence,
            review_status=event.review_status.value,
            camera_id=event.camera_id,
            ended_at=event.ended_at,
        )
        if event.student_id is None:
            report.unattributed.append(flagged)
            continue
        if event.student_id not in visible_students:
            # A combined hall can hold a section this caller does not teach. Their students'
            # events are not this caller's to read.
            continue
        entry = by_student.get(event.student_id)
        if entry is None:
            entry = FlaggedStudent(
                student_id=event.student_id,
                name=student.name if student else None,
                student_number=student.student_number if student else None,
            )
            by_student[event.student_id] = entry
        entry.events.append(flagged)

    report.flagged = sorted(by_student.values(), key=lambda f: f.name or "")
    return report
