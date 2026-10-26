"""Live attendance: starting a session, recording marks, review, and Finalize (plan §9.2, D3).

The rule this whole module exists to enforce (root CLAUDE.md, decision D3):

    **AI results are a draft until the instructor clicks Finalize.**

So a session moves `active -> ended -> finalized`, and *no absence exists* until that last step.
Anything the model decided carries `marked_by="ai"`, a confidence and `review_status`; anything
a human decided carries `marked_by="instructor:<sis_user_id>"` and is written to
`manual_override_log`. The two are never merged into one undifferentiated "attendance" number.

Every function takes `now` explicitly, the same as `scheduling_service`, so the ticker and the
tests can drive time.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit.models import ManualOverrideLog
from app.core.enums import (
    AttendanceReviewStatus,
    AttendanceSessionStatus,
    AttendanceStatus,
    EnrollmentStatus,
    Role,
)
from app.core.errors import APIError
from app.core.identity.principal import Principal
from app.core.reference.academic import CourseSection, SectionEnrollment
from app.core.reference.people import Student
from app.features.attendance.models import Attendance, AttendanceSession
from app.features.scheduling.service import ScheduledSession

AI_ACTOR = "ai"


def instructor_actor(principal: Principal) -> str:
    return f"instructor:{principal.sis_user_id}"


@dataclass(frozen=True)
class RosterEntry:
    student_id: uuid.UUID
    section_id: uuid.UUID
    name: str
    student_number: str


@dataclass(frozen=True)
class AttendanceRecord:
    student_id: uuid.UUID
    name: str
    student_number: str
    section_id: uuid.UUID
    status: AttendanceStatus
    confidence: float | None
    marked_by: str
    review_status: AttendanceReviewStatus
    timestamp: datetime


# -- roster -----------------------------------------------------------------------------------


async def session_roster(session: AsyncSession, attendance: AttendanceSession) -> list[RosterEntry]:
    """Everyone currently enrolled in any section this session covers.

    Read live rather than frozen at session start: a student who drops mid-semester should stop
    appearing, and one enrolled this morning should appear this afternoon.
    """
    rows = (
        await session.execute(
            select(
                SectionEnrollment.student_id,
                SectionEnrollment.section_id,
                Student.name,
                Student.student_number,
            )
            .join(Student, Student.id == SectionEnrollment.student_id)
            .where(
                SectionEnrollment.section_id.in_(attendance.section_ids),
                SectionEnrollment.status == EnrollmentStatus.ENROLLED,
            )
            .order_by(Student.name)
        )
    ).all()
    return [RosterEntry(row[0], row[1], row[2], row[3]) for row in rows]


async def roster_section_for(
    session: AsyncSession, attendance: AttendanceSession, student_id: uuid.UUID
) -> uuid.UUID | None:
    """The student's OWN section within this session.

    Combined sessions (spec §4.4) cover several sections at once, but every attendance row is
    recorded under the section the student is actually enrolled in — that is what the reports
    and the absence counts are grouped by.
    """
    section_id: uuid.UUID | None = await session.scalar(
        select(SectionEnrollment.section_id).where(
            SectionEnrollment.section_id.in_(attendance.section_ids),
            SectionEnrollment.student_id == student_id,
            SectionEnrollment.status == EnrollmentStatus.ENROLLED,
        )
    )
    return section_id


# -- lifecycle --------------------------------------------------------------------------------


async def active_session_for(
    session: AsyncSession, *, scheduled: ScheduledSession, university_id: uuid.UUID
) -> AttendanceSession | None:
    """The session already started for this scheduled slot, if any (starting twice is a no-op)."""
    statement = select(AttendanceSession).where(
        AttendanceSession.university_id == university_id,
        AttendanceSession.course_id == scheduled.course_id,
        AttendanceSession.session_date == scheduled.session_date,
        AttendanceSession.start_time == scheduled.starts_at,
        AttendanceSession.status != AttendanceSessionStatus.FINALIZED,
    )
    found: AttendanceSession | None = await session.scalar(statement)
    return found


async def start_session(
    session: AsyncSession,
    principal: Principal,
    *,
    scheduled: ScheduledSession,
    now: datetime,
) -> tuple[AttendanceSession, bool]:
    """Begin taking attendance for the session happening now. Returns (session, created)."""
    existing = await active_session_for(
        session, scheduled=scheduled, university_id=principal.university.id
    )
    if existing is not None:
        return existing, False

    if scheduled.instructor_id is None:
        raise APIError(
            422, "section_has_no_instructor", "This session has no instructor assigned in the SIS"
        )

    attendance = AttendanceSession(
        university_id=principal.university.id,
        course_id=scheduled.course_id,
        section_ids=[section.id for section in scheduled.sections],
        instructor_id=scheduled.instructor_id,
        source=scheduled.source,
        adhoc_session_id=scheduled.adhoc_session_id,
        session_date=scheduled.session_date,
        start_time=scheduled.starts_at,
        end_time=scheduled.ends_at,
        status=AttendanceSessionStatus.ACTIVE,
        started_by=principal.sis_user_id,
    )
    session.add(attendance)
    await session.flush()
    return attendance, True


async def end_session(
    session: AsyncSession, attendance: AttendanceSession, *, now: datetime
) -> AttendanceSession:
    """Stop the cameras. Nothing is decided here — absences appear only at Finalize."""
    if attendance.status is AttendanceSessionStatus.FINALIZED:
        raise APIError(409, "already_finalized", "This session has already been finalized")
    if attendance.status is AttendanceSessionStatus.ACTIVE:
        attendance.status = AttendanceSessionStatus.ENDED
        attendance.ended_at = now
        await session.flush()
    return attendance


async def finalize_session(
    session: AsyncSession,
    attendance: AttendanceSession,
    principal: Principal,
    *,
    now: datetime,
) -> list[Attendance]:
    """Write the absences and close the session (D3).

    This is the moment an absence starts to exist. Everyone on the roster without a present mark
    becomes `absent`, attributed to the instructor who finalized — not to the AI, which only
    ever observed who it *did* see.
    """
    if attendance.status is AttendanceSessionStatus.FINALIZED:
        raise APIError(409, "already_finalized", "This session has already been finalized")
    if attendance.status is AttendanceSessionStatus.ACTIVE:
        await end_session(session, attendance, now=now)

    roster = await session_roster(session, attendance)
    recorded = set(
        (
            await session.scalars(
                select(Attendance.student_id).where(Attendance.session_id == attendance.id)
            )
        ).all()
    )

    absences = [
        Attendance(
            session_id=attendance.id,
            student_id=entry.student_id,
            section_id=entry.section_id,
            timestamp=now,
            status=AttendanceStatus.ABSENT,
            confidence=None,
            marked_by=instructor_actor(principal),
            review_status=AttendanceReviewStatus.CONFIRMED,
        )
        for entry in roster
        if entry.student_id not in recorded
    ]
    session.add_all(absences)

    attendance.status = AttendanceSessionStatus.FINALIZED
    attendance.finalized_at = now
    attendance.finalized_by = principal.sis_user_id
    await session.flush()
    return absences


# -- marks ------------------------------------------------------------------------------------


async def mark_present_by_ai(
    session: AsyncSession,
    attendance: AttendanceSession,
    *,
    student_id: uuid.UUID,
    section_id: uuid.UUID,
    confidence: float,
    now: datetime,
) -> Attendance | None:
    """Record what the model saw. Returns None if the student already has a record.

    `review_status` stays `unreviewed`: the instructor has not looked at it yet, and the
    database enforces that an AI mark carries a confidence.
    """
    existing = await session.scalar(
        select(Attendance).where(
            Attendance.session_id == attendance.id, Attendance.student_id == student_id
        )
    )
    if existing is not None:
        return None

    record = Attendance(
        session_id=attendance.id,
        student_id=student_id,
        section_id=section_id,
        timestamp=now,
        status=AttendanceStatus.PRESENT,
        confidence=confidence,
        marked_by=AI_ACTOR,
        review_status=AttendanceReviewStatus.UNREVIEWED,
    )
    session.add(record)
    await session.flush()
    return record


async def set_record(
    session: AsyncSession,
    attendance: AttendanceSession,
    principal: Principal,
    *,
    student_id: uuid.UUID,
    status: AttendanceStatus,
    reason: str | None,
    now: datetime,
) -> Attendance:
    """An instructor sets a student's attendance by hand. Always logged (spec §4.7)."""
    section_id = await roster_section_for(session, attendance, student_id)
    if section_id is None:
        raise APIError(404, "not_on_roster", "That student is not enrolled in this session")

    record = await session.scalar(
        select(Attendance).where(
            Attendance.session_id == attendance.id, Attendance.student_id == student_id
        )
    )
    previous = (
        {
            "status": record.status.value,
            "marked_by": record.marked_by,
            "confidence": record.confidence,
            "review_status": record.review_status.value,
        }
        if record is not None
        else None
    )

    if record is None:
        record = Attendance(
            session_id=attendance.id,
            student_id=student_id,
            section_id=section_id,
            timestamp=now,
            status=status,
            confidence=None,
            marked_by=instructor_actor(principal),
            review_status=AttendanceReviewStatus.OVERRIDDEN,
        )
        session.add(record)
    else:
        record.status = status
        record.marked_by = instructor_actor(principal)
        record.review_status = AttendanceReviewStatus.OVERRIDDEN
        # The model's confidence described a mark the instructor has now replaced, so keeping it
        # would attach the AI's certainty to a human's decision.
        record.confidence = None
        record.timestamp = now

    session.add(
        ManualOverrideLog(
            performed_by=principal.sis_user_id,
            performed_by_role=principal.role.value,
            action_type="attendance_override",
            target_record_id=str(record.id) if record.id else str(attendance.id),
            reason=reason,
            details={
                "session_id": str(attendance.id),
                "student_id": str(student_id),
                "from": previous,
                "to": status.value,
            },
        )
    )
    await session.flush()
    return record


async def confirm_ai_mark(
    session: AsyncSession,
    attendance: AttendanceSession,
    principal: Principal,
    *,
    student_id: uuid.UUID,
    now: datetime,
) -> Attendance:
    """The instructor agrees with what the model saw.

    The mark stays `marked_by="ai"` — a human agreeing does not make it a human observation —
    but `review_status` becomes `confirmed`, which is what separates "looked at" from "not yet".
    """
    record = await session.scalar(
        select(Attendance).where(
            Attendance.session_id == attendance.id, Attendance.student_id == student_id
        )
    )
    if record is None:
        raise APIError(404, "no_such_record", "That student has no attendance record here")
    record.review_status = AttendanceReviewStatus.CONFIRMED
    await session.flush()
    return record


# -- reading ----------------------------------------------------------------------------------


async def records_for(
    session: AsyncSession, attendance: AttendanceSession
) -> list[AttendanceRecord]:
    rows = (
        await session.execute(
            select(Attendance, Student.name, Student.student_number)
            .join(Student, Student.id == Attendance.student_id)
            .where(Attendance.session_id == attendance.id)
            .order_by(Student.name)
        )
    ).all()
    return [
        AttendanceRecord(
            student_id=record.student_id,
            name=name,
            student_number=number,
            section_id=record.section_id,
            status=record.status,
            confidence=record.confidence,
            marked_by=record.marked_by,
            review_status=record.review_status,
            timestamp=record.timestamp,
        )
        for record, name, number in rows
    ]


async def sessions_awaiting_finalization(
    session: AsyncSession, principal: Principal
) -> Sequence[AttendanceSession]:
    """Ended sessions the caller still has to finalize.

    Spec §4.11 D keeps these off the dashboard: they are over, so they are listed on the
    Attendance page instead, where the instructor can review and finalize them.
    """
    statement = (
        select(AttendanceSession)
        .where(
            AttendanceSession.university_id == principal.university.id,
            AttendanceSession.status == AttendanceSessionStatus.ENDED,
        )
        .order_by(AttendanceSession.end_time.desc())
    )
    if principal.role is Role.INSTRUCTOR and principal.instructor is not None:
        statement = statement.where(AttendanceSession.instructor_id == principal.instructor.id)
    return (await session.scalars(statement)).all()


async def can_manage(
    session: AsyncSession, principal: Principal, attendance: AttendanceSession
) -> bool:
    """Directors manage any session in their university; instructors only their own."""
    if attendance.university_id != principal.university.id:
        return False
    if principal.role is Role.DIRECTOR:
        return True
    if principal.role is Role.INSTRUCTOR and principal.instructor is not None:
        return attendance.instructor_id == principal.instructor.id
    return False


async def present_count(session: AsyncSession, attendance: AttendanceSession) -> int:
    return int(
        await session.scalar(
            select(func.count(Attendance.id)).where(
                Attendance.session_id == attendance.id,
                Attendance.status == AttendanceStatus.PRESENT,
            )
        )
        or 0
    )


async def visible_section_ids(session: AsyncSession, principal: Principal) -> set[uuid.UUID]:
    """Sections the caller may see attendance for — used to scope WebSocket events."""
    from app.core.identity.access import visible_sections

    rows = await session.scalars(visible_sections(principal).with_only_columns(CourseSection.id))
    return set(rows.all())
