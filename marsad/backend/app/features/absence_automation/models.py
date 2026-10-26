"""Absence automation configuration and state (spec §4.6; state machine in root CLAUDE.md §4)."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import DropPromptStatus
from app.core.orm import (
    ACTOR_ID_LENGTH,
    Base,
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    str_enum,
)


class AbsenceAutomationConfig(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "absence_automation_config"
    __table_args__ = (
        CheckConstraint("warning_threshold >= 1", name="warning_positive"),
        CheckConstraint("drop_threshold >= warning_threshold", name="drop_after_warning"),
        CheckConstraint("re_ask_interval >= 1", name="re_ask_positive"),
    )

    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT"), unique=True
    )
    warning_threshold: Mapped[int]
    drop_threshold: Mapped[int]
    re_ask_interval: Mapped[int] = mapped_column(default=1, server_default=text("1"))
    updated_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))


class AbsenceAutomationState(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per student + course + semester automation state. The absence COUNT is never stored here;
    it is always derived from final attendance records."""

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
