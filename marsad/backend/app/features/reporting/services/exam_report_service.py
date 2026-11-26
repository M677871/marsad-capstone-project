from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import PreAttendanceStatus
from app.core.identity.services.principal import Principal
from app.features.proctoring import ExamSession, exam_service
from app.features.reporting.repositories import exam_report_repository


@dataclass
class ExamAttendee:
    student_id: uuid.UUID
    name: str
    student_number: str
    section_id: uuid.UUID
    course_id: uuid.UUID
    first_detected_at: object | None = None
    confidence: float | None = None


@dataclass
class FlaggedEvent:
    id: uuid.UUID
    event_type: str
    timestamp: object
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
    unattributed: list[FlaggedEvent] = field(default_factory=list)
    provisional: bool = False


async def exam_report(
    session: AsyncSession, principal: Principal, exam_id: uuid.UUID
) -> ExamReport:
    """The report for one exam."""
    exam = await exam_service.load_for(session, principal, exam_id)

    rows = await exam_report_repository.register(session, principal, exam)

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

    events = await exam_report_repository.events(session, exam)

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
