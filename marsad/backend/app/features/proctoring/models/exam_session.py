"""One exam over one or more sections (spec §4.5)."""

import uuid
from datetime import datetime

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import ACTOR_ID_LENGTH, Base, CreatedAtMixin, UUIDPrimaryKeyMixin, str_enum
from app.core.enums import (
    ExamStatus,
)


class ExamSession(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "exam_sessions"
    __table_args__ = (
        CheckConstraint("scheduled_end > start_time", name="end_after_start"),
        CheckConstraint("grace_minutes >= 0", name="grace_not_negative"),
        CheckConstraint("cardinality(course_section_ids) >= 1", name="has_sections"),
        Index("ix_exam_sessions_university_status", "university_id", "status"),
    )

    university_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("universities.id", ondelete="RESTRICT")
    )
    # One section, all sections of a course, or several courses combined in one exam hall.
    course_section_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid(as_uuid=True)))
    created_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))
    start_time: Mapped[datetime]
    scheduled_end: Mapped[datetime]
    grace_minutes: Mapped[int] = mapped_column(default=15, server_default=text("15"))
    status: Mapped[ExamStatus] = mapped_column(
        str_enum(ExamStatus, "exam_status"), default=ExamStatus.PRE_ATTENDANCE
    )
    pre_attendance_closed_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]
