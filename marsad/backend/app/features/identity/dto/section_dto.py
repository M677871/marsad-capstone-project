import uuid

from app.features.reference import CourseSummary, InstructorSummary, SemesterSummary
from app.shared.dto import APIModel


class SectionResponse(APIModel):
    id: uuid.UUID
    sis_section_id: str
    section_name: str
    room: str | None
    course: CourseSummary
    semester: SemesterSummary
    instructor: InstructorSummary | None
