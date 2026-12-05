from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.proctoring.enums.proctoring_enums import ExamStatus, PreAttendanceStatus
from app.features.proctoring.models import ExamPreAttendance, ExamSession
from app.features.proctoring.repositories import (
    exam_repository,
    pre_attendance_repository,
    reference_repository,
)
from app.features.proctoring.validators import (
    found_exam,
    require_not_ended,
    require_pre_attendance,
    require_sections,
    require_single_section_per_student,
    require_visible_sections,
)
from app.features.reference import Course, Instructor
from app.shared.middleware.authenticate import Principal, Role
from app.shared.middleware.authorize import visible_section_ids

logger = logging.getLogger("app.exams")


@dataclass(frozen=True)
class RosterEntry:
    """One student in the exam, with the course and section they are sitting it for."""

    student_id: uuid.UUID
    section_id: uuid.UUID
    course_id: uuid.UUID
    name: str
    student_number: str
    email: str | None
    phone: str | None


@dataclass
class GraceResult:
    """What closing the grace window decided."""

    exam: ExamSession
    present: list[uuid.UUID] = field(default_factory=list)
    absent: list[ExamPreAttendance] = field(default_factory=list)


async def exam_roster(session: AsyncSession, exam: ExamSession) -> list[RosterEntry]:
    """Everyone enrolled in any section this exam covers."""
    rows = await reference_repository.roster(session, exam)
    return [RosterEntry(*row) for row in rows]


async def start_exam(
    session: AsyncSession,
    principal: Principal,
    *,
    section_ids: list[uuid.UUID],
    duration_minutes: int,
    grace_minutes: int,
    now: datetime,
) -> ExamSession:
    """Begin an exam over one or more sections."""
    require_sections(section_ids)

    visible = await visible_section_ids(session, principal)
    unknown = [sid for sid in section_ids if sid not in visible]
    require_visible_sections(unknown)

    exam = ExamSession(
        university_id=principal.university.id,
        course_section_ids=list(dict.fromkeys(section_ids)),
        created_by=principal.sis_user_id,
        start_time=now,
        scheduled_end=now + timedelta(minutes=duration_minutes),
        grace_minutes=grace_minutes,
        status=ExamStatus.PRE_ATTENDANCE,
    )
    exam_repository.add(session, exam)
    await exam_repository.flush(session)

    roster = await exam_roster(session, exam)

    seen: dict[uuid.UUID, str] = {}
    clashing: list[str] = []
    for entry in roster:
        if entry.student_id in seen:
            clashing.append(entry.name)
        seen[entry.student_id] = entry.name
    require_single_section_per_student(clashing)

    pre_attendance_repository.add_pending(session, exam, roster)
    await exam_repository.flush(session)
    return exam


def grace_closes_at(exam: ExamSession) -> datetime:
    return exam.start_time + timedelta(minutes=exam.grace_minutes)


async def record_recognition(
    session: AsyncSession,
    exam: ExamSession,
    *,
    student_id: uuid.UUID,
    confidence: float,
    now: datetime,
) -> ExamPreAttendance | None:
    """The first recognition of a student sets their arrival time; later ones are ignored."""
    row = await pre_attendance_repository.for_student(session, exam, student_id)
    if row is None or row.first_detected_at is not None:
        return None
    row.first_detected_at = now
    row.confidence = confidence
    await exam_repository.flush(session)
    return row


async def close_grace_window(
    session: AsyncSession, exam: ExamSession, *, now: datetime
) -> GraceResult:
    """Settle the register (spec §4.5 step 4): recognised students present, everyone else absent."""
    require_pre_attendance(exam)

    rows = await pre_attendance_repository.for_update(session, exam)
    result = GraceResult(exam=exam)
    for row in rows:
        if row.first_detected_at is not None:
            row.status = PreAttendanceStatus.PRESENT
            result.present.append(row.student_id)
        else:
            row.status = PreAttendanceStatus.ABSENT
            result.absent.append(row)

    exam.status = ExamStatus.MONITORING
    exam.pre_attendance_closed_at = now
    await exam_repository.flush(session)
    logger.info(
        "exam %s pre-attendance closed: %d present, %d absent",
        exam.id,
        len(result.present),
        len(result.absent),
    )
    return result


async def end_exam(session: AsyncSession, exam: ExamSession, *, now: datetime) -> ExamSession:
    """Stop monitoring."""
    require_not_ended(exam)
    if exam.status is ExamStatus.PRE_ATTENDANCE:
        await close_grace_window(session, exam, now=now)
    exam.status = ExamStatus.ENDED
    exam.ended_at = now
    await exam_repository.flush(session)
    return exam


async def instructor_for_section(session: AsyncSession, section_id: uuid.UUID) -> Instructor | None:
    """The instructor of one section — resolved per student, per spec §4.5."""
    return await reference_repository.instructor_for_section(session, section_id)


async def can_manage(session: AsyncSession, principal: Principal, exam: ExamSession) -> bool:
    """Directors manage any exam in their university; instructors those covering their sections."""
    if exam.university_id != principal.university.id:
        return False
    if principal.role is Role.DIRECTOR:
        return True
    if principal.role is not Role.INSTRUCTOR or principal.instructor is None:
        return False
    visible = await visible_section_ids(session, principal)
    return any(section_id in visible for section_id in exam.course_section_ids)


async def managed_exam(
    session: AsyncSession, principal: Principal, exam_id: uuid.UUID
) -> ExamSession | None:
    """The exam with this id, if the caller manages it."""
    exam = await exam_repository.get(session, exam_id)
    if exam is None or not await can_manage(session, principal, exam):
        return None
    return exam


async def load_for(session: AsyncSession, principal: Principal, exam_id: uuid.UUID) -> ExamSession:
    return found_exam(await managed_exam(session, principal, exam_id))


async def active_exams_for(session: AsyncSession, principal: Principal) -> list[ExamSession]:
    """Exams still running that this caller can see."""
    exams = await exam_repository.running_in_university(session, principal)
    return await _visible_to(session, principal, exams)


async def ended_exams_awaiting_review(
    session: AsyncSession, principal: Principal
) -> list[tuple[ExamSession, int]]:
    """Ended exams this caller can see that still hold unreviewed events, with how many."""
    rows = [
        (exam, int(count))
        for exam, count in await exam_repository.ended_with_unreviewed(session, principal)
    ]
    visible = {exam.id for exam in await _visible_to(session, principal, [e for e, _ in rows])}
    return [(exam, count) for exam, count in rows if exam.id in visible]


async def _visible_to(
    session: AsyncSession, principal: Principal, exams: list[ExamSession]
) -> list[ExamSession]:
    if principal.role is Role.DIRECTOR:
        return exams
    visible = await visible_section_ids(session, principal)
    return [
        exam
        for exam in exams
        if any(section_id in visible for section_id in exam.course_section_ids)
    ]


async def courses_in(session: AsyncSession, exam: ExamSession) -> list[Course]:
    return await reference_repository.courses_in(session, exam)


async def pre_attendance_counts(session: AsyncSession, exam: ExamSession) -> dict[str, int]:
    rows = await pre_attendance_repository.status_counts(session, exam)
    counts = {status.value: 0 for status in PreAttendanceStatus}
    for status, count in rows:
        counts[status.value] = int(count)
    return counts
