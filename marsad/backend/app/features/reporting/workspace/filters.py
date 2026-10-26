"""The filters every workspace view shares, and the scope they resolve to.

A view is always Semester → Course, optionally narrowed to one section and to a date range.
Resolving it is also where access is decided, on the server, for every endpoint:

* the course must be one the caller can already open elsewhere (`_course_in_scope`: 404 for a
  course in another university or one they do not teach);
* the sections are only ever the caller's own visible ones (`visible_sections`, the single RBAC
  query). A section filter can narrow that set, never widen it: asking for somebody else's
  section is a 404 like any other thing that is not yours.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.identity.principal import Principal
from app.core.reference.academic import Course, CourseSection, Semester
from app.features.reporting.scope import (
    _course_in_scope,
    _semester_in_scope,
    _visible_section_ids,
)


@dataclass(frozen=True)
class ReportFilters:
    semester_id: uuid.UUID
    course_id: uuid.UUID
    section_id: uuid.UUID | None = None
    date_from: date | None = None
    date_to: date | None = None


@dataclass
class ReportScope:
    course: Course
    semester: Semester
    #: The caller's visible sections of this course in this semester, narrowed by the section
    #: filter, ordered by name. Rows are scoped to these.
    sections: list[CourseSection]
    #: Every section of this course in this semester, visible or not. Counts that §4.6 acted on
    #: are course-wide (D-REP-6), so they look across all of them.
    course_section_ids: set[uuid.UUID]
    date_from: date | None
    date_to: date | None
    timezone: ZoneInfo

    @property
    def section_ids(self) -> list[uuid.UUID]:
        return [section.id for section in self.sections]

    def section_name(self, section_id: uuid.UUID) -> str | None:
        return next((s.section_name for s in self.sections if s.id == section_id), None)

    def local_midnight(self, day: date) -> datetime:
        """The UTC instant a local calendar day starts, in the university's timezone."""
        return datetime.combine(day, time.min, tzinfo=self.timezone).astimezone(UTC)

    @property
    def starts_at(self) -> datetime | None:
        return self.local_midnight(self.date_from) if self.date_from else None

    @property
    def ends_before(self) -> datetime | None:
        return self.local_midnight(self.date_to + timedelta(days=1)) if self.date_to else None

    @property
    def semester_window(self) -> tuple[datetime, datetime]:
        """The semester as instants, for records that carry a time but no semester."""
        return (
            self.local_midnight(self.semester.start_date),
            self.local_midnight(self.semester.end_date + timedelta(days=1)),
        )


async def resolve_scope(
    session: AsyncSession, principal: Principal, filters: ReportFilters
) -> ReportScope:
    if filters.date_from and filters.date_to and filters.date_from > filters.date_to:
        raise APIError(422, "invalid_date_range", "The start date is after the end date")
    course = await _course_in_scope(session, principal, filters.course_id)
    semester = await _semester_in_scope(session, principal, filters.semester_id)

    in_course = select(CourseSection).where(
        CourseSection.course_id == course.id, CourseSection.semester_id == semester.id
    )
    every_section = set(
        (await session.scalars(in_course.with_only_columns(CourseSection.id))).all()
    )
    sections = list(
        (
            await session.scalars(
                in_course.where(CourseSection.id.in_(_visible_section_ids(principal))).order_by(
                    CourseSection.section_name
                )
            )
        ).all()
    )
    if filters.section_id is not None:
        sections = [s for s in sections if s.id == filters.section_id]
        if not sections:
            raise APIError(404, "section_not_found", "No such section")
    return ReportScope(
        course=course,
        semester=semester,
        sections=sections,
        course_section_ids=every_section,
        date_from=filters.date_from,
        date_to=filters.date_to,
        timezone=ZoneInfo(principal.university.timezone),
    )
