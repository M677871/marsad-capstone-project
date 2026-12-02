"""The SIS contract (spec §3.5): every response is validated against these models."""

from datetime import date
from datetime import time as time_of_day
from typing import Literal

from pydantic import BaseModel, ConfigDict


class _SISModel(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class SISUniversity(_SISModel):
    id: str
    name: str
    logo_url: str | None


class SISSemester(_SISModel):
    id: str
    university_id: str
    name: str
    start_date: date
    end_date: date


class SISStudent(_SISModel):
    id: str
    user_id: str
    university_id: str
    name: str
    student_number: str
    status: Literal["active", "inactive"]
    email: str
    phone: str | None


class SISInstructor(_SISModel):
    id: str
    user_id: str
    university_id: str
    name: str
    email: str
    phone: str | None


class SISCourse(_SISModel):
    id: str
    university_id: str
    course_code: str
    course_name: str


class SISSection(_SISModel):
    id: str
    course_id: str
    semester_id: str
    section_name: str
    instructor_id: str | None
    room: str | None


class SISScheduleEntry(_SISModel):
    id: str
    section_id: str
    day_of_week: Literal[
        "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"
    ]
    start_time: time_of_day
    end_time: time_of_day


class SISAssignedSection(_SISModel):
    id: str
    course_id: str
    semester_id: str
    section_name: str


class SISUserInfoUser(_SISModel):
    id: str
    email: str
    role: Literal["director", "instructor", "student"]
    university_id: str


class SISUserInfoProfile(_SISModel):
    name: str


class SISUserInfo(_SISModel):
    user: SISUserInfoUser
    profile: SISUserInfoProfile | None


class _PublicKeyResponse(_SISModel):
    publicKey: str  # noqa: N815  (field name fixed by the SIS contract)


class _DropResponse(_SISModel):
    success: Literal[True]
