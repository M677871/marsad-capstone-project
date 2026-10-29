"""Who a user is."""

from enum import StrEnum


class Role(StrEnum):
    DIRECTOR = "director"
    INSTRUCTOR = "instructor"
    STUDENT = "student"


class StudentStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
