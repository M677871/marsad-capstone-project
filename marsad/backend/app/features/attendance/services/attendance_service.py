from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit.models import ManualOverrideLog
from app.core.enums import (
    AttendanceReviewStatus,
    AttendanceSessionStatus,
    AttendanceStatus,
    Role,
)
from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.features.attendance.models import Attendance, AttendanceSession
from app.features.attendance.repositories import (
    attendance_repository,
    roster_repository,
    section_repository,
    session_repository,
)
from app.features.scheduling import ScheduledSession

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
    if finalized is not None:
        raise APIError(
            409,
            "already_finalized",
            "Attendance for this class has already been finalized. Its register is in Reports.",
        )

    if scheduled.instructor_id is None:
        raise APIError(
            422, "section_has_no_instructor", "This session has no instructor assigned in the SIS"
        )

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
    if attendance.status is AttendanceSessionStatus.FINALIZED:
        raise APIError(409, "already_finalized", "This session has already been finalized")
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
    if attendance.status is AttendanceSessionStatus.FINALIZED:
        raise APIError(409, "already_finalized", "This session has already been finalized")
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
    section_id = await roster_repository.roster_section_for(session, attendance, student_id)
    if section_id is None:
        raise APIError(404, "not_on_roster", "That student is not enrolled in this session")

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

    attendance_repository.add_override_log(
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
    record = await attendance_repository.record_for(session, attendance, student_id)
    if record is None:
        raise APIError(404, "no_such_record", "That student has no attendance record here")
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


async def present_count(session: AsyncSession, attendance: AttendanceSession) -> int:
    return await attendance_repository.present_count(session, attendance)


async def visible_section_ids(session: AsyncSession, principal: Principal) -> set[uuid.UUID]:
    """Sections the caller may see attendance for — used to scope WebSocket events."""
    return await section_repository.visible_ids(session, principal)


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
