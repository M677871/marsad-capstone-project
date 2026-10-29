"""The ticker's job for live attendance."""

from app.features.attendance.jobs.attendance_jobs import end_overdue_sessions

__all__ = ["end_overdue_sessions"]
