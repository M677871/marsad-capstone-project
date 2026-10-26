import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from app.core.enums import Role, StudentStatus
from app.core.schemas import (
    APIModel,
    CourseSummary,
    InstructorSummary,
    SemesterSummary,
    UniversitySummary,
)


class StudentProfile(APIModel):
    type: Literal["student"] = "student"
    id: uuid.UUID
    sis_student_id: str
    name: str
    student_number: str
    email: str
    status: StudentStatus


class InstructorProfile(APIModel):
    type: Literal["instructor"] = "instructor"
    id: uuid.UUID
    sis_instructor_id: str
    name: str
    email: str


class DirectorProfile(APIModel):
    type: Literal["director"] = "director"
    name: str | None


Profile = Annotated[
    StudentProfile | InstructorProfile | DirectorProfile, Field(discriminator="type")
]


class MeResponse(APIModel):
    role: Role
    sis_user_id: str
    token_expires_at: datetime
    university: UniversitySummary
    profile: Profile


class BrandingResponse(APIModel):
    university_id: uuid.UUID
    name: str
    logo_url: str | None


class SectionResponse(APIModel):
    id: uuid.UUID
    sis_section_id: str
    section_name: str
    room: str | None
    course: CourseSummary
    semester: SemesterSummary
    instructor: InstructorSummary | None
