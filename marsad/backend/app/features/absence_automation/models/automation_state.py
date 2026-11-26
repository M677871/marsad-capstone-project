import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    Base,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class AbsenceAutomationState(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per student + course + semester automation state."""

    __tablename__ = "absence_automation_state"
    __table_args__ = (UniqueConstraint("student_id", "course_id", "semester_id"),)

    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="RESTRICT"))
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="RESTRICT"))
    semester_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("semesters.id", ondelete="RESTRICT"))
    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_sections.id", ondelete="RESTRICT")
    )
    warning_sent_at: Mapped[datetime | None]
    count_at_last_no: Mapped[int | None]
    dropped_at: Mapped[datetime | None]
