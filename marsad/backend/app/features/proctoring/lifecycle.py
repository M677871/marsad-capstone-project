"""Exam sessions: start, pre-attendance, the grace window, and ending (spec §4.5, plan §9.3).

An exam has two halves and they behave differently:

* **pre-attendance** — the same recognition pipeline as live attendance, running against the
  combined roster. Students arriving late are still recognised, which is what the grace window
  is for.
* **monitoring** — the grace window has closed, the register is settled, and the cameras switch
  to watching for the three conditions in §4.5.

One exam can cover several sections and even several courses sharing a hall. Everything here is
careful to resolve things **per student** rather than per exam: a combined exam's roster spans
courses, and an absence notice has to reach *that student's own* instructor, not whoever happens
to be in the room.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    EnrollmentStatus,
    ExamStatus,
    PreAttendanceStatus,
    ProctoringReviewStatus,
    Role,
)
from app.core.errors import APIError
from app.core.identity.access import visible_sections
from app.core.identity.principal import Principal
from app.core.reference.academic import (
    Course,
    CourseSection,
    InstructorAssignment,
    SectionEnrollment,
)
from app.core.reference.people import Instructor, Student
from app.features.proctoring.models import (
    ExamPreAttendance,
    ExamSession,
    ProctoringEvent,
)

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
    """Everyone enrolled in any section this exam covers.

    Read live rather than frozen at start: a student who dropped this morning should not be
    marked absent from an exam they are no longer enrolled in.
    """
    rows = (
        await session.execute(
            select(
                SectionEnrollment.student_id,
                SectionEnrollment.section_id,
                CourseSection.course_id,
                Student.name,
                Student.student_number,
                Student.email,
                Student.phone,
            )
            .join(CourseSection, CourseSection.id == SectionEnrollment.section_id)
            .join(Student, Student.id == SectionEnrollment.student_id)
            .where(
                SectionEnrollment.section_id.in_(exam.course_section_ids),
                SectionEnrollment.status == EnrollmentStatus.ENROLLED,
            )
            .order_by(Student.name)
        )
    ).all()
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
    """Begin an exam over one or more sections. Pre-attendance starts immediately."""
    if not section_ids:
        raise APIError(422, "no_sections", "An exam needs at least one section")

    visible = set(
        (
            await session.scalars(visible_sections(principal).with_only_columns(CourseSection.id))
        ).all()
    )
    unknown = [sid for sid in section_ids if sid not in visible]
    if unknown:
        raise APIError(404, "section_not_found", "One or more sections are not yours to examine")

    exam = ExamSession(
        university_id=principal.university.id,
        course_section_ids=list(dict.fromkeys(section_ids)),  # de-duplicated, order kept
        created_by=principal.sis_user_id,
        start_time=now,
        scheduled_end=now + timedelta(minutes=duration_minutes),
        grace_minutes=grace_minutes,
        status=ExamStatus.PRE_ATTENDANCE,
    )
    session.add(exam)
    await session.flush()

    # A row per student from the start, all `pending`: the register exists before anyone is
    # recognised, so "who has not arrived" is answerable at any moment during the grace window.
    roster = await exam_roster(session, exam)

    # One student cannot sit two of these papers at once, and the data must not pretend they
    # can. Silently keeping one section would send their absence notice to the wrong
    # instructor and count it against the wrong course — precisely what spec 4.5 asks to be
    # resolved correctly per student. So this is refused, naming who clashes.
    seen: dict[uuid.UUID, str] = {}
    clashing: list[str] = []
    for entry in roster:
        if entry.student_id in seen:
            clashing.append(entry.name)
        seen[entry.student_id] = entry.name
    if clashing:
        raise APIError(
            422,
            "student_in_two_sections",
            "These students are enrolled in more than one section of this exam, so their "
            "results could not be attributed to a single course: "
            f"{', '.join(sorted(set(clashing)))}. "
            "Split the exam, or correct the enrolments in the SIS.",
            details={"students": sorted(set(clashing))},
        )

    session.add_all(
        ExamPreAttendance(
            exam_session_id=exam.id,
            student_id=entry.student_id,
            course_id=entry.course_id,
            section_id=entry.section_id,
            status=PreAttendanceStatus.PENDING,
        )
        for entry in roster
    )
    await session.flush()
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
    """The first recognition of a student sets their arrival time; later ones are ignored.

    Returns the row only when this was the first sighting, so the caller knows whether to
    announce an arrival.
    """
    row = await session.scalar(
        select(ExamPreAttendance).where(
            ExamPreAttendance.exam_session_id == exam.id,
            ExamPreAttendance.student_id == student_id,
        )
    )
    if row is None or row.first_detected_at is not None:
        return None
    row.first_detected_at = now
    row.confidence = confidence
    # Still `pending`: nobody is "present" until the grace window closes and the register is
    # settled. Until then this is an arrival, not a verdict.
    await session.flush()
    return row


async def close_grace_window(
    session: AsyncSession, exam: ExamSession, *, now: datetime
) -> GraceResult:
    """Settle the register (spec §4.5 step 4): recognised students present, everyone else absent.

    This is the moment an exam absence starts to exist — the equivalent of Finalize for a
    lecture, except that the clock does it rather than a person, because the spec says the grace
    window is what decides.
    """
    if exam.status is not ExamStatus.PRE_ATTENDANCE:
        raise APIError(409, "grace_already_closed", "Pre-attendance is already settled")

    rows = list(
        await session.scalars(
            select(ExamPreAttendance)
            .where(ExamPreAttendance.exam_session_id == exam.id)
            .with_for_update()
        )
    )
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
    await session.flush()
    logger.info(
        "exam %s pre-attendance closed: %d present, %d absent",
        exam.id,
        len(result.present),
        len(result.absent),
    )
    return result


async def end_exam(session: AsyncSession, exam: ExamSession, *, now: datetime) -> ExamSession:
    """Stop monitoring. The post-exam report is available immediately afterwards."""
    if exam.status is ExamStatus.ENDED:
        raise APIError(409, "already_ended", "That exam has already ended")
    if exam.status is ExamStatus.PRE_ATTENDANCE:
        # Ending during the grace window still has to settle the register, or the students who
        # never arrived would sit in `pending` for ever and never be told.
        await close_grace_window(session, exam, now=now)
    exam.status = ExamStatus.ENDED
    exam.ended_at = now
    await session.flush()
    return exam


async def instructor_for_section(session: AsyncSession, section_id: uuid.UUID) -> Instructor | None:
    """The instructor of one section — resolved per student, per spec §4.5."""
    found: Instructor | None = await session.scalar(
        select(Instructor)
        .join(InstructorAssignment, InstructorAssignment.instructor_id == Instructor.id)
        .where(InstructorAssignment.section_id == section_id)
        .limit(1)
    )
    return found


async def can_manage(session: AsyncSession, principal: Principal, exam: ExamSession) -> bool:
    """Directors manage any exam in their university; instructors those covering their sections."""
    if exam.university_id != principal.university.id:
        return False
    if principal.role is Role.DIRECTOR:
        return True
    if principal.role is not Role.INSTRUCTOR or principal.instructor is None:
        return False
    visible = set(
        (
            await session.scalars(visible_sections(principal).with_only_columns(CourseSection.id))
        ).all()
    )
    return any(section_id in visible for section_id in exam.course_section_ids)


async def load_for(session: AsyncSession, principal: Principal, exam_id: uuid.UUID) -> ExamSession:
    exam = await session.get(ExamSession, exam_id)
    if exam is None or not await can_manage(session, principal, exam):
        raise APIError(404, "exam_not_found", "No such exam session")
    return exam


async def active_exams_for(session: AsyncSession, principal: Principal) -> list[ExamSession]:
    """Exams still running that this caller can see."""
    statement = (
        select(ExamSession)
        .where(
            ExamSession.university_id == principal.university.id,
            ExamSession.status != ExamStatus.ENDED,
        )
        .order_by(ExamSession.start_time.desc())
    )
    exams = list((await session.scalars(statement)).all())
    return await _visible_to(session, principal, exams)


async def ended_exams_awaiting_review(
    session: AsyncSession, principal: Principal
) -> list[tuple[ExamSession, int]]:
    """Ended exams this caller can see that still hold unreviewed events, with how many.

    An exam leaves the running list the moment it ends, but its flags do not review themselves:
    without this, one left unreviewed at the end would have no page to be reviewed on.
    """
    unreviewed = (
        select(ProctoringEvent.exam_session_id.label("exam_id"), func.count().label("unreviewed"))
        .where(ProctoringEvent.review_status == ProctoringReviewStatus.UNREVIEWED)
        .group_by(ProctoringEvent.exam_session_id)
        .subquery()
    )
    statement = (
        select(ExamSession, unreviewed.c.unreviewed)
        .join(unreviewed, unreviewed.c.exam_id == ExamSession.id)
        .where(
            ExamSession.university_id == principal.university.id,
            ExamSession.status == ExamStatus.ENDED,
        )
        .order_by(ExamSession.ended_at.desc())
    )
    rows = [(exam, int(count)) for exam, count in (await session.execute(statement)).all()]
    visible = {exam.id for exam in await _visible_to(session, principal, [e for e, _ in rows])}
    return [(exam, count) for exam, count in rows if exam.id in visible]


async def _visible_to(
    session: AsyncSession, principal: Principal, exams: list[ExamSession]
) -> list[ExamSession]:
    """A director sees every exam; an instructor, those that include one of their sections."""
    if principal.role is Role.DIRECTOR:
        return exams
    visible = set(
        (
            await session.scalars(visible_sections(principal).with_only_columns(CourseSection.id))
        ).all()
    )
    return [
        exam
        for exam in exams
        if any(section_id in visible for section_id in exam.course_section_ids)
    ]


async def courses_in(session: AsyncSession, exam: ExamSession) -> list[Course]:
    return list(
        await session.scalars(
            select(Course)
            .join(CourseSection, CourseSection.course_id == Course.id)
            .where(CourseSection.id.in_(exam.course_section_ids))
            .distinct()
        )
    )


async def pre_attendance_counts(session: AsyncSession, exam: ExamSession) -> dict[str, int]:
    rows = (
        await session.execute(
            select(ExamPreAttendance.status, func.count(ExamPreAttendance.id))
            .where(ExamPreAttendance.exam_session_id == exam.id)
            .group_by(ExamPreAttendance.status)
        )
    ).all()
    counts = {status.value: 0 for status in PreAttendanceStatus}
    for status, count in rows:
        counts[status.value] = int(count)
    return counts
