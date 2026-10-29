"""The timetable reads behind "what is on today" (spec §4.11): weekly slots and extra sessions."""

from collections.abc import Sequence
from datetime import date

from sqlalchemy import Row, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import DayOfWeek
from app.core.identity.services.access import visible_sections
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course, CourseSection, SectionSchedule, Semester
from app.core.reference.models.people import Instructor
from app.features.scheduling.models import AdhocAttendanceSession


async def weekly_slots_on(
    session: AsyncSession, principal: Principal, *, weekday: DayOfWeek, day: date
) -> Sequence[Row[tuple[SectionSchedule, CourseSection, Course, Instructor]]]:
    """The regular weekly slots on `day` of the sections the caller can see."""
    visible_ids = select(visible_sections(principal).subquery().c.id)
    return (
        await session.execute(
            select(SectionSchedule, CourseSection, Course, Instructor)
            .join(CourseSection, SectionSchedule.section_id == CourseSection.id)
            .join(Course, Course.id == CourseSection.course_id)
            .join(Semester, Semester.id == CourseSection.semester_id)
            .outerjoin(Instructor, Instructor.id == CourseSection.instructor_id)
            .where(
                SectionSchedule.section_id.in_(visible_ids),
                SectionSchedule.day_of_week == weekday,
                # Only the semester that actually contains this date.
                Semester.start_date <= day,
                Semester.end_date >= day,
            )
        )
    ).all()


async def extra_sessions_on(
    session: AsyncSession, principal: Principal, *, day: date
) -> Sequence[Row[tuple[AdhocAttendanceSession, CourseSection, Course, Instructor]]]:
    """The extra sessions on `day` of the sections the caller can see."""
    visible_ids = select(visible_sections(principal).subquery().c.id)
    return (
        await session.execute(
            select(AdhocAttendanceSession, CourseSection, Course, Instructor)
            .join(CourseSection, AdhocAttendanceSession.section_id == CourseSection.id)
            .join(Course, Course.id == CourseSection.course_id)
            .outerjoin(Instructor, Instructor.id == AdhocAttendanceSession.instructor_id)
            .where(
                AdhocAttendanceSession.section_id.in_(visible_ids),
                AdhocAttendanceSession.session_date == day,
            )
        )
    ).all()
