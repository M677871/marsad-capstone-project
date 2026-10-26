"""Notification wording (spec §4.6).

The message bodies are the spec's sentences, word for word. They are here as one small module so
that "what the student is told" is reviewable in one place, and so changing it is a deliberate
edit rather than something that drifts inside a service function.

The same text goes out over email and WhatsApp. WhatsApp has no subject line, so the subject is
used only by email.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Message:
    subject: str
    body: str


def absence_warning_student(
    *, student_name: str, count: int, course_name: str, course_code: str
) -> Message:
    return Message(
        subject=f"Attendance warning — {course_code}",
        body=(
            f"Dear {student_name}, you have reached {count} absences in "
            f"{course_name} ({course_code}). Continued absences may affect your standing in "
            "this course."
        ),
    )


def absence_warning_instructor(
    *, student_name: str, student_number: str, count: int, course_name: str, course_code: str
) -> Message:
    return Message(
        subject=f"Attendance warning — {student_name}, {course_code}",
        body=(f"{student_name} ({student_number}) has reached {count} absences in {course_name}."),
    )


def drop_reminder_student(*, student_name: str, count: int, course_name: str) -> Message:
    """Sent when the instructor answers **No** to a drop prompt (spec §4.6)."""
    return Message(
        subject="Attendance reminder",
        body=(
            f"Dear {student_name}, you have reached {count} absences in {course_name}. "
            "Please contact your instructor if you have questions about your attendance "
            "standing."
        ),
    )


def drop_prompt_text(*, student_name: str, count: int, course_name: str) -> str:
    """The in-platform prompt. Never emailed or sent over WhatsApp — it is a decision to make."""
    return (
        f"{student_name} has reached {count} absences in {course_name}. "
        "Drop this student from the course?"
    )


def exam_absence_student(*, course_name: str, exam_date: str) -> Message:
    """Spec §4.5: sent the moment the grace window closes."""
    return Message(
        subject=f"Exam absence — {course_name}",
        body=f"You were marked absent for the {course_name} exam on {exam_date}.",
    )


def exam_absence_instructor(
    *, student_name: str, student_number: str, course_name: str, exam_date: str
) -> Message:
    return Message(
        subject=f"Exam absence — {student_name}, {course_name}",
        body=(
            f"{student_name} ({student_number}) was marked absent for the {course_name} exam "
            f"on {exam_date}."
        ),
    )
