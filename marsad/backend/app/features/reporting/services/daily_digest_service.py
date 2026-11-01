"""Spec §4.7 B: the daily absence digest. What it reads is in
`repositories/daily_digest_repository.py`; the rules every report follows are in
`report_service.py`."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AttendanceSessionStatus
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course
from app.features.reporting.repositories import daily_digest_repository
from app.features.reporting.services.scope_service import course_in_scope

# -- B. the daily absence digest (spec §4.7 B) ----------------------------------------------------


@dataclass
class DigestAbsence:
    student_id: uuid.UUID
    name: str
    student_number: str
    section_id: uuid.UUID
    session_id: uuid.UUID
    start_time: object
    #: What put this row here: the AI never writes an absence, so this is always a person.
    marked_by: str


@dataclass
class DailyDigest:
    course: Course
    day: date
    absences: list[DigestAbsence] = field(default_factory=list)
    sessions_finalized: int = 0
    #: Sessions held that day that nobody has finalized yet. Absences do not exist until
    #: Finalize (D3), so without this number an empty digest could equally mean "nobody was
    #: absent" or "you have not finished taking attendance" (D-REP-4).
    sessions_awaiting_finalization: int = 0


async def daily_digest(
    session: AsyncSession, principal: Principal, *, course_id: uuid.UUID, day: date
) -> DailyDigest:
    """Who was absent in this course on this day (spec §4.7 B)."""
    course = await course_in_scope(session, principal, course_id)
    digest = DailyDigest(course=course, day=day)

    counts = await daily_digest_repository.session_counts(
        session, principal, course_id=course_id, day=day
    )
    for status, count in counts:
        if status is AttendanceSessionStatus.FINALIZED:
            digest.sessions_finalized = int(count)
        else:
            digest.sessions_awaiting_finalization += int(count)

    rows = await daily_digest_repository.absences(session, principal, course_id=course_id, day=day)

    digest.absences = [
        DigestAbsence(
            student_id=student.id,
            name=student.name,
            student_number=student.student_number,
            section_id=row.section_id,
            session_id=row.session_id,
            start_time=start_time,
            marked_by=row.marked_by,
        )
        for row, student, start_time in rows
    ]
    return digest
