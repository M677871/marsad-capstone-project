"""Every database read the report workspace makes, one module per thing it reads.

ORM only, and each read covers a whole set — a roster, a list of sessions, a list of exams — in
one grouped or joined query, so a page costs the same number of queries for 4 students as for
400. The absence count is not here: it comes from `absence_automation.final_absence_counts`, the
one definition of it (D-REP-2).

Array columns (`section_ids`, `course_section_ids`) are matched in Python after a course- or
university-wide query, the way the history report and `exam_service` already do: a session or an
exam covers a handful of sections, so there is nothing worth a GIN index.
"""

from app.features.reporting.workspace.repositories import (
    attendance_repository,
    audit_repository,
    automation_repository,
    exam_repository,
    roster_repository,
    section_repository,
)

__all__ = [
    "attendance_repository",
    "audit_repository",
    "automation_repository",
    "exam_repository",
    "roster_repository",
    "section_repository",
]
