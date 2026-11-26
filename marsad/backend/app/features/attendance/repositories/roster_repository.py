from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Row, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import EnrollmentStatus
from app.core.reference.models.academic import SectionEnrollment
from app.core.reference.models.people import Student
from app.features.attendance.models import AttendanceSession


async def enrolled(
    session: AsyncSession, attendance: AttendanceSession
) -> Sequence[Row[tuple[uuid.UUID, uuid.UUID, str, str]]]:
    """Student id, own section id, name and number of everyone enrolled, by name."""
    return (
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


async def roster_section_for(
    session: AsyncSession, attendance: AttendanceSession, student_id: uuid.UUID
) -> uuid.UUID | None:
    """The student's OWN section within this session."""
    section_id: uuid.UUID | None = await session.scalar(
        select(SectionEnrollment.section_id).where(
            SectionEnrollment.section_id.in_(attendance.section_ids),
            SectionEnrollment.student_id == student_id,
            SectionEnrollment.status == EnrollmentStatus.ENROLLED,
        )
    )
    return section_id
