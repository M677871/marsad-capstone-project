from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from app.shared.errors import APIError

if TYPE_CHECKING:
    from app.features.reference import Course, Semester


def course_in_university(course: Course | None, university_id: uuid.UUID) -> Course:
    if course is None or course.university_id != university_id:
        raise APIError(404, "course_not_found", "No such course")
    return course


def require_course_visible(visible: bool | None) -> None:
    """A course of the university that the caller does not teach is just as unknown."""
    if not visible:
        raise APIError(404, "course_not_found", "No such course")


def semester_in_university(semester: Semester | None, university_id: uuid.UUID) -> Semester:
    if semester is None or semester.university_id != university_id:
        raise APIError(404, "semester_not_found", "No such semester")
    return semester
