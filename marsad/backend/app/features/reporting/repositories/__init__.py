"""What the reports read: one module per report, and the scope every report shares."""

from app.features.reporting.repositories import (
    daily_digest_repository,
    exam_report_repository,
    history_repository,
    scope_repository,
    semester_summary_repository,
    student_records_repository,
)

__all__ = [
    "daily_digest_repository",
    "exam_report_repository",
    "history_repository",
    "scope_repository",
    "semester_summary_repository",
    "student_records_repository",
]
