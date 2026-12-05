from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.attendance.enums.attendance_enums import (
    AttendanceReviewStatus,
    AttendanceSessionStatus,
    AttendanceStatus,
)
from app.features.attendance.models import Attendance, AttendanceSession
from app.features.attendance.repositories import (
    attendance_repository,
    roster_repository,
    section_repository,
    session_repository,
)
from app.features.attendance.validators import (
    found_current,
    found_record,
    found_session,
    on_roster,
    require_editable,
    require_instructor,
    require_not_finalized,
    require_register_not_finalized,
)
from app.features.audit import ManualOverrideLog, override_log_repository
from app.features.reference import Course, CourseSection
from app.features.scheduling import ScheduledSession, current_session, todays_sessions
from app.shared.middleware.authenticate import Principal, Role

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


async def session_roster(session: AsyncSession, attendance: AttendanceSession) -> list[RosterEntry]:
    """Everyone currently enrolled in any section this session covers."""
    rows = await roster_repository.enrolled(session, attendance)
    return [RosterEntry(row[0], row[1], row[2], row[3]) for row in rows]


async def start_session(
    session: AsyncSession,
    principal: Principal,
    *,
    scheduled: ScheduledSession,
    now: datetime,
) -> tuple[AttendanceSession, bool]:
    """Begin taking attendance for the session happening now.

    One meeting has one register: starting again returns the open session, and a meeting whose
    register is finalized cannot be started again, so its absences are never counted twice.
    """
    university_id = principal.university.id
    await session_repository.lock_meeting(session, course_id=scheduled.course_id)
    existing = await session_repository.active_session_for(
        session, scheduled=scheduled, university_id=university_id
    )
    if existing is not None:
        return existing, False

    finalized = await session_repository.finalized_session_for(
        session, scheduled=scheduled, university_id=university_id
    )
    require_register_not_finalized(finalized)

    require_instructor(scheduled.instructor_id)

    attendance = AttendanceSession(
        university_id=university_id,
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
    session_repository.add(session, attendance)
    await session_repository.flush(session)
    return attendance, True


async def end_session(
    session: AsyncSession, attendance: AttendanceSession, *, now: datetime
) -> AttendanceSession:
    """Stop the cameras."""
    require_not_finalized(attendance)
    if attendance.status is AttendanceSessionStatus.ACTIVE:
        attendance.status = AttendanceSessionStatus.ENDED
        attendance.ended_at = now
        await session_repository.flush(session)
    return attendance


async def finalize_session(
    session: AsyncSession,
    attendance: AttendanceSession,
    principal: Principal,
    *,
    now: datetime,
) -> list[Attendance]:
    """Write the absences and close the session (D3)."""
    require_not_finalized(attendance)
    if attendance.status is AttendanceSessionStatus.ACTIVE:
        await end_session(session, attendance, now=now)

    roster = await session_roster(session, attendance)
    recorded = set(await attendance_repository.recorded_student_ids(session, attendance))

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
    attendance_repository.add_all(session, absences)

    attendance.status = AttendanceSessionStatus.FINALIZED
    attendance.finalized_at = now
    attendance.finalized_by = principal.sis_user_id
    await session_repository.flush(session)
    return absences


async def mark_present_by_ai(
    session: AsyncSession,
    attendance: AttendanceSession,
    *,
    student_id: uuid.UUID,
    section_id: uuid.UUID,
    confidence: float,
    now: datetime,
) -> Attendance | None:
    """Record what the model saw."""
    existing = await attendance_repository.record_for(session, attendance, student_id)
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
    attendance_repository.add(session, record)
    await session_repository.flush(session)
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
    """An instructor sets a student's attendance by hand."""
    section_id = on_roster(
        await roster_repository.roster_section_for(session, attendance, student_id)
    )

    record = await attendance_repository.record_for(session, attendance, student_id)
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
        attendance_repository.add(session, record)
    else:
        record.status = status
        record.marked_by = instructor_actor(principal)
        record.review_status = AttendanceReviewStatus.OVERRIDDEN
        record.confidence = None
        record.timestamp = now

    override_log_repository.add(
        session,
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
        ),
    )
    await session_repository.flush(session)
    return record


async def confirm_ai_mark(
    session: AsyncSession,
    attendance: AttendanceSession,
    principal: Principal,
    *,
    student_id: uuid.UUID,
    now: datetime,
) -> Attendance:
    """The instructor agrees with what the model saw."""
    record = found_record(await attendance_repository.record_for(session, attendance, student_id))
    record.review_status = AttendanceReviewStatus.CONFIRMED
    await session_repository.flush(session)
    return record


async def records_for(
    session: AsyncSession, attendance: AttendanceSession
) -> list[AttendanceRecord]:
    rows = await attendance_repository.with_students(session, attendance)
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
    """Ended sessions the caller still has to finalize."""
    return await session_repository.awaiting_finalization(session, principal)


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


async def managed_session(
    session: AsyncSession, principal: Principal, session_id: uuid.UUID
) -> AttendanceSession | None:
    """The attendance session with this id, if the caller manages it."""
    attendance = await session_repository.get(session, session_id)
    if attendance is None or not await can_manage(session, principal, attendance):
        return None
    return attendance


async def require_session(
    session: AsyncSession, principal: Principal, session_id: uuid.UUID
) -> AttendanceSession:
    """The attendance session the caller manages; anything else is a 404."""
    return found_session(await managed_session(session, principal, session_id))


async def session_by_id(session: AsyncSession, session_id: uuid.UUID) -> AttendanceSession | None:
    return await session_repository.get(session, session_id)


async def session_parts(
    session: AsyncSession, attendance: AttendanceSession
) -> tuple[Course | None, Sequence[CourseSection]]:
    """The session's course and sections, for describing it."""
    course = await section_repository.course(session, attendance.course_id)
    sections = await section_repository.by_ids(session, attendance.section_ids)
    return course, sections


async def start_current(
    session: AsyncSession, principal: Principal, *, session_key: str, now: datetime
) -> AttendanceSession:
    """Start the session happening now, named by the key of the detected session (spec §4.11)."""
    detected, _ = await current_session(session, principal, now=now)
    candidates = list(await todays_sessions(session, principal, now=now))
    if detected is not None and all(item.key != detected.key for item in candidates):
        candidates.append(detected)
    scheduled = found_current(next((item for item in candidates if item.key == session_key), None))

    attendance, _created = await start_session(session, principal, scheduled=scheduled, now=now)
    await session.commit()
    return attendance


async def end_managed(
    session: AsyncSession, principal: Principal, session_id: uuid.UUID, *, now: datetime
) -> AttendanceSession:
    """Stop the cameras of a session the caller manages."""
    attendance = await require_session(session, principal, session_id)
    await end_session(session, attendance, now=now)
    await session.commit()
    return attendance


async def override_record(
    session: AsyncSession,
    principal: Principal,
    session_id: uuid.UUID,
    *,
    student_id: uuid.UUID,
    status: AttendanceStatus,
    reason: str | None,
    now: datetime,
) -> AttendanceSession:
    """An instructor sets a student's attendance by hand (never in a finalized session)."""
    attendance = await require_session(session, principal, session_id)
    require_editable(attendance)
    await set_record(
        session,
        attendance,
        principal,
        student_id=student_id,
        status=status,
        reason=reason,
        now=now,
    )
    await session.commit()
    return attendance


async def confirm_suggestion(
    session: AsyncSession,
    principal: Principal,
    session_id: uuid.UUID,
    *,
    student_id: uuid.UUID,
    confirm: bool,
    now: datetime,
) -> AttendanceSession:
    """A borderline match: confirming marks the student present; dismissing writes nothing."""
    attendance = await require_session(session, principal, session_id)
    if confirm:
        await set_record(
            session,
            attendance,
            principal,
            student_id=student_id,
            status=AttendanceStatus.PRESENT,
            reason="confirmed a borderline match",
            now=now,
        )
        await session.commit()
    return attendance


async def confirm_mark(
    session: AsyncSession,
    principal: Principal,
    session_id: uuid.UUID,
    *,
    student_id: uuid.UUID,
    now: datetime,
) -> AttendanceSession:
    """The instructor agrees with what the model saw."""
    attendance = await require_session(session, principal, session_id)
    await confirm_ai_mark(session, attendance, principal, student_id=student_id, now=now)
    await session.commit()
    return attendance


async def present_count(session: AsyncSession, attendance: AttendanceSession) -> int:
    return await attendance_repository.present_count(session, attendance)


@dataclass(frozen=True)
class MeetingAttendance:
    """How far a meeting's attendance has gone: its session and that session's status."""

    session_id: uuid.UUID
    status: AttendanceSessionStatus


async def meeting_attendance(
    session: AsyncSession, *, university_id: uuid.UUID, meetings: Sequence[ScheduledSession]
) -> dict[str, MeetingAttendance]:
    """Each meeting's attendance, by meeting key; an open session wins over a finalized one."""
    if not meetings:
        return {}
    rows = await session_repository.sessions_on_days(
        session, university_id=university_id, days={meeting.session_date for meeting in meetings}
    )
    by_meeting: dict[tuple[uuid.UUID, datetime], AttendanceSession] = {}
    for row in rows:
        known = by_meeting.get((row.course_id, row.start_time))
        if known is None or known.status is AttendanceSessionStatus.FINALIZED:
            by_meeting[(row.course_id, row.start_time)] = row
    found: dict[str, MeetingAttendance] = {}
    for meeting in meetings:
        match = by_meeting.get((meeting.course_id, meeting.starts_at))
        if match is not None:
            found[meeting.key] = MeetingAttendance(session_id=match.id, status=match.status)
    return found
