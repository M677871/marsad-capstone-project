"""Session auto-detection and "today" for the dashboard (spec §4.11).

The governing rule: an instructor never picks a course manually — the system works out what is
happening right now from the synced schedule plus any ad-hoc sessions.

All functions take `now` explicitly so callers (and tests with a frozen clock) control time.
Schedule rows hold local wall-clock times; they are interpreted in the tenant university's IANA
timezone and converted to UTC instants.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import DayOfWeek, SessionSource
from app.core.identity.access import visible_sections
from app.core.identity.principal import Principal
from app.core.reference.academic import Course, CourseSection, SectionSchedule, Semester
from app.core.reference.people import Instructor
from app.features.scheduling.models import AdhocAttendanceSession


@dataclass(frozen=True)
class SessionSection:
    id: uuid.UUID
    section_name: str
    room: str | None


@dataclass
class _CombinedSlot:
    course: Course
    semester_id: uuid.UUID
    instructor: Instructor | None
    sections: list[SessionSection]


@dataclass(frozen=True)
class ScheduledSession:
    """One occurrence on one day: a regular weekly slot or an ad-hoc extra session."""

    key: str
    source: SessionSource
    course_id: uuid.UUID
    course_code: str
    course_name: str
    semester_id: uuid.UUID
    sections: tuple[SessionSection, ...]
    instructor_id: uuid.UUID | None
    instructor_name: str | None
    session_date: date
    start_time: time
    end_time: time
    starts_at: datetime
    ends_at: datetime
    adhoc_session_id: uuid.UUID | None = None

    @property
    def rooms(self) -> tuple[str, ...]:
        seen = {section.room for section in self.sections if section.room}
        return tuple(sorted(seen))

    def state(self, now: datetime) -> Literal["upcoming", "in_progress", "finished"]:
        if now >= self.ends_at:
            return "finished"
        return "in_progress" if now >= self.starts_at else "upcoming"


def tenant_timezone(principal: Principal) -> ZoneInfo:
    return ZoneInfo(principal.university.timezone)


def local_date(now: datetime, tz: ZoneInfo) -> date:
    return now.astimezone(tz).date()


def to_instant(day: date, moment: time, tz: ZoneInfo) -> datetime:
    """Local wall-clock time on a date → a UTC instant.

    On a DST boundary Python resolves ambiguous/non-existent times with fold=0; universities do
    not schedule classes at 02:00, so this is not worth more machinery.
    """
    return datetime.combine(day, moment, tzinfo=tz).astimezone(UTC)


async def sessions_on(
    session: AsyncSession, principal: Principal, *, day: date
) -> list[ScheduledSession]:
    """Every session the caller can see on `day`: regular weekly slots plus ad-hoc sessions."""
    tz = tenant_timezone(principal)
    visible_ids = select(visible_sections(principal).subquery().c.id)
    weekday = DayOfWeek(day.strftime("%A"))

    scheduled = (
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

    # Sections of the SAME course meeting at the same time with the same instructor are one
    # combined session (spec §4.4); attendance is still recorded per section later.
    combined: dict[tuple[uuid.UUID, time, time, uuid.UUID | None], _CombinedSlot] = {}
    for slot, section, course, instructor in scheduled:
        key = (course.id, slot.start_time, slot.end_time, section.instructor_id)
        entry = combined.get(key)
        if entry is None:
            entry = _CombinedSlot(
                course=course, semester_id=section.semester_id, instructor=instructor, sections=[]
            )
            combined[key] = entry
        entry.sections.append(SessionSection(section.id, section.section_name, section.room))

    results: list[ScheduledSession] = []
    for (course_id, start, end, instructor_id), entry in combined.items():
        results.append(
            ScheduledSession(
                key=f"schedule:{course_id}:{day.isoformat()}:{start:%H%M}-{end:%H%M}",
                source=SessionSource.SCHEDULE,
                course_id=course_id,
                course_code=entry.course.course_code,
                course_name=entry.course.course_name,
                semester_id=entry.semester_id,
                sections=tuple(sorted(entry.sections, key=lambda s: s.section_name)),
                instructor_id=instructor_id,
                instructor_name=entry.instructor.name if entry.instructor else None,
                session_date=day,
                start_time=start,
                end_time=end,
                starts_at=to_instant(day, start, tz),
                ends_at=to_instant(day, end, tz),
            )
        )

    adhoc = (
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
    for extra, section, course, instructor in adhoc:
        results.append(
            ScheduledSession(
                key=f"adhoc:{extra.id}",
                source=SessionSource.ADHOC,
                course_id=course.id,
                course_code=course.course_code,
                course_name=course.course_name,
                semester_id=section.semester_id,
                sections=(SessionSection(section.id, section.section_name, section.room),),
                instructor_id=extra.instructor_id,
                instructor_name=instructor.name if instructor else None,
                session_date=day,
                start_time=extra.start_time,
                end_time=extra.end_time,
                starts_at=to_instant(day, extra.start_time, tz),
                ends_at=to_instant(day, extra.end_time, tz),
                adhoc_session_id=extra.id,
            )
        )

    results.sort(key=lambda s: (s.starts_at, s.course_code))
    return results


async def todays_sessions(
    session: AsyncSession, principal: Principal, *, now: datetime
) -> list[ScheduledSession]:
    """Today's sessions that have not finished yet.

    A session disappears from the dashboard the moment it ends (spec §4.11 D).
    """
    day = local_date(now, tenant_timezone(principal))
    return [s for s in await sessions_on(session, principal, day=day) if s.ends_at > now]


async def current_session(
    session: AsyncSession, principal: Principal, *, now: datetime
) -> tuple[ScheduledSession | None, int]:
    """The session happening right now, plus how many other sessions also overlap `now`.

    Returns (None, 0) when nothing is scheduled — the Attendance page then offers no course
    picker at all (spec §4.11 C).
    """
    day = local_date(now, tenant_timezone(principal))
    live = [
        s for s in await sessions_on(session, principal, day=day) if s.starts_at <= now < s.ends_at
    ]
    if not live:
        return None, 0
    return live[0], len(live) - 1
