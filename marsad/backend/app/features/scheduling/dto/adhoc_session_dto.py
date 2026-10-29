"""Creating and listing extra sessions (spec §4.11 B)."""

import uuid
from datetime import date, datetime

from pydantic import Field, model_validator

from app.core.dto import APIModel, InstructorSummary, SessionCourse, SessionSectionResponse
from app.core.reference.models.academic import Course, CourseSection
from app.core.reference.models.people import Instructor
from app.features.scheduling.models import AdhocAttendanceSession
from app.features.scheduling.validators import TIME_PATTERN, require_end_after_start


class AdhocSessionCreate(APIModel):
    section_id: uuid.UUID
    date: date
    start_time: str = Field(pattern=TIME_PATTERN)
    end_time: str = Field(pattern=TIME_PATTERN)

    @model_validator(mode="after")
    def _end_after_start(self) -> "AdhocSessionCreate":
        require_end_after_start(self.start_time, self.end_time)
        return self


class AdhocSessionResponse(APIModel):
    id: uuid.UUID
    course: SessionCourse
    section: SessionSectionResponse
    instructor: InstructorSummary | None
    date: date
    start_time: str
    end_time: str
    created_at: datetime

    @classmethod
    def from_rows(
        cls,
        adhoc: AdhocAttendanceSession,
        section: CourseSection,
        course: Course,
        instructor: Instructor | None,
    ) -> "AdhocSessionResponse":
        return cls(
            id=adhoc.id,
            course=SessionCourse.model_validate(course),
            section=SessionSectionResponse(
                id=section.id, section_name=section.section_name, room=section.room
            ),
            instructor=InstructorSummary.model_validate(instructor) if instructor else None,
            date=adhoc.session_date,
            start_time=adhoc.start_time.strftime("%H:%M"),
            end_time=adhoc.end_time.strftime("%H:%M"),
            created_at=adhoc.created_at,
        )
