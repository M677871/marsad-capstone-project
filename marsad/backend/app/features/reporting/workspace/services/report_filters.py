from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course, CourseSection, Semester
from app.features.reporting.services.scope_service import course_in_scope, semester_in_scope
from app.features.reporting.workspace.repositories import section_repository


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
    sections: list[CourseSection]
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
    course = await course_in_scope(session, principal, filters.course_id)
    semester = await semester_in_scope(session, principal, filters.semester_id)

    every_section = await section_repository.course_section_ids(session, course, semester)
    sections = await section_repository.visible_course_sections(
        session, principal, course, semester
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
