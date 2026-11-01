"""The sections the caller can see: GET /api/sections."""

import uuid

from app.core.dto import APIModel, CourseSummary, InstructorSummary, SemesterSummary


class SectionResponse(APIModel):
    id: uuid.UUID
    sis_section_id: str
    section_name: str
    room: str | None
    course: CourseSummary
    semester: SemesterSummary
    instructor: InstructorSummary | None
