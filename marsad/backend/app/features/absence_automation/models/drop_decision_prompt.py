"""The in-platform Yes/No question to the instructor."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    ACTOR_ID_LENGTH,
    Base,
    CreatedAtMixin,
    UUIDPrimaryKeyMixin,
    str_enum,
)
from app.core.enums import DropPromptStatus


class DropDecisionPrompt(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """An in-platform Yes/No prompt to the instructor — never emailed or WhatsApped."""

    __tablename__ = "drop_decision_prompts"
    __table_args__ = (
        # At most one open prompt (pending, or awaiting retry after an SIS failure) per
        # student + course + semester.
        Index(
            "uq_drop_decision_prompts_open",
            "student_id",
            "course_id",
            "semester_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'sis_failed')"),
        ),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="RESTRICT"))
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="RESTRICT"))
    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_sections.id", ondelete="RESTRICT")
    )
    semester_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("semesters.id", ondelete="RESTRICT"))
    absence_count: Mapped[int]
    status: Mapped[DropPromptStatus] = mapped_column(
        str_enum(DropPromptStatus, "drop_prompt_status"), default=DropPromptStatus.PENDING
    )
    last_error: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[str | None] = mapped_column(String(ACTOR_ID_LENGTH))
    decided_at: Mapped[datetime | None]
    reason: Mapped[str | None] = mapped_column(Text)
