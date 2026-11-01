"""Extra sessions an instructor adds outside the regular SIS timetable (spec §4.11 B)."""

import uuid
from datetime import date, time

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class AdhocAttendanceSession(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """An instructor-created EXTRA session outside the regular SIS schedule (spec §4.11 B)."""

    __tablename__ = "adhoc_attendance_sessions"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="end_after_start"),
        Index("ix_adhoc_attendance_sessions_instructor_date", "instructor_id", "date"),
    )

    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_sections.id", ondelete="RESTRICT")
    )
    instructor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("instructors.id", ondelete="RESTRICT")
    )
    session_date: Mapped[date] = mapped_column("date", Date)
    start_time: Mapped[time]
    end_time: Mapped[time]
