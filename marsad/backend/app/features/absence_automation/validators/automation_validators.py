from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from app.features.absence_automation.enums.automation_enums import DropPromptStatus
from app.shared.errors import APIError

if TYPE_CHECKING:
    from app.features.absence_automation.models import DropDecisionPrompt
    from app.features.reference import Course, CourseSection, Student


def course_in_university(course: Course | None, university_id: uuid.UUID) -> Course:
    if course is None or course.university_id != university_id:
        raise APIError(404, "course_not_found", "No such course in your university")
    return course


def found_open_prompt(prompt: DropDecisionPrompt | None) -> DropDecisionPrompt:
    """A visible prompt that has not been answered yet (a failed SIS drop can be retried)."""
    if prompt is None:
        raise APIError(404, "prompt_not_found", "No such drop decision prompt")
    if prompt.status in (DropPromptStatus.YES, DropPromptStatus.NO):
        raise APIError(409, "already_decided", "That prompt has already been answered")
    return prompt


def prompt_context(
    student: Student | None, course: Course | None, section: CourseSection | None
) -> tuple[Student, Course, CourseSection]:
    if student is None or course is None or section is None:  # pragma: no cover
        raise APIError(404, "prompt_context_missing", "The prompt refers to data that is gone")
    return student, course, section
