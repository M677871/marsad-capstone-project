import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from app.features.reference import StudentStatus, UniversitySummary
from app.shared.dto import APIModel
from app.shared.middleware.authenticate import Role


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
