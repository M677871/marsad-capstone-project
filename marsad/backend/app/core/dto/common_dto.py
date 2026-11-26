import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UniversitySummary(APIModel):
    id: uuid.UUID
    sis_university_id: str
    name: str | None
    timezone: str


class CourseSummary(APIModel):
    id: uuid.UUID
    sis_course_id: str
    course_code: str
    course_name: str


class SemesterSummary(APIModel):
    id: uuid.UUID
    name: str
    start_date: date
    end_date: date


class InstructorSummary(APIModel):
    id: uuid.UUID
    name: str


class SessionCourse(APIModel):
    id: uuid.UUID
    course_code: str
    course_name: str


class SessionSectionResponse(APIModel):
    id: uuid.UUID
    section_name: str
    room: str | None
