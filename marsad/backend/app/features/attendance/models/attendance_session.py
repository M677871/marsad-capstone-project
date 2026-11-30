import uuid
from datetime import date, datetime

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

from app.core.database import (
    ACTOR_ID_LENGTH,
    Base,
    CreatedAtMixin,
    UUIDPrimaryKeyMixin,
    str_enum,
)
from app.core.enums import (
    AttendanceSessionStatus,
    SessionSource,
)


class AttendanceSession(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One attendance-taking session; may combine several sections of the same course."""

    __tablename__ = "attendance_sessions"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="end_after_start"),
        CheckConstraint("cardinality(section_ids) >= 1", name="has_sections"),
        Index("ix_attendance_sessions_instructor_status", "instructor_id", "status"),
        Index("ix_attendance_sessions_course_date", "course_id", "session_date"),
        # One open session per meeting (course + start instant): a page reload, a double click or
        # two devices all reach the same register.
        Index(
            "uq_attendance_sessions_open_meeting",
            "course_id",
            "session_date",
            "start_time",
            unique=True,
            postgresql_where=text("status <> 'finalized'"),
        ),
    )

    university_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("universities.id", ondelete="RESTRICT")
    )
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="RESTRICT"))
    section_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid(as_uuid=True)))
    instructor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("instructors.id", ondelete="RESTRICT")
    )
    source: Mapped[SessionSource] = mapped_column(str_enum(SessionSource, "session_source"))
    adhoc_session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("adhoc_attendance_sessions.id", ondelete="RESTRICT")
    )
    session_date: Mapped[date]
    start_time: Mapped[datetime]
    end_time: Mapped[datetime]
    status: Mapped[AttendanceSessionStatus] = mapped_column(
        str_enum(AttendanceSessionStatus, "attendance_session_status"),
        default=AttendanceSessionStatus.ACTIVE,
    )
    started_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))
    ended_at: Mapped[datetime | None]
    finalized_at: Mapped[datetime | None]
    finalized_by: Mapped[str | None] = mapped_column(String(ACTOR_ID_LENGTH))
