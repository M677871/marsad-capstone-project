import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.features.proctoring.clips.enums.clip_enums import ClipScope, ClipStatus
from app.shared.database import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, str_enum

STORAGE_KEY_LENGTH = 200


class ProctoringClip(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A short video of one flagged moment, for an instructor to watch before deciding."""

    __tablename__ = "proctoring_clips"
    __table_args__ = (
        UniqueConstraint("event_id"),
        Index("ix_proctoring_clips_recording_id", "recording_id"),
        Index("ix_proctoring_clips_storage_key", "storage_key"),
        Index("ix_proctoring_clips_status_purge_after", "status", "purge_after"),
        CheckConstraint(
            "(status = 'ready') = (storage_key IS NOT NULL)", name="file_only_when_ready"
        ),
        CheckConstraint(
            "status <> 'failed' OR failure_reason IS NOT NULL", name="failure_has_reason"
        ),
        CheckConstraint("(status = 'expired') = (purged_at IS NOT NULL)", name="purge_recorded"),
        CheckConstraint(
            "status <> 'ready' OR (started_at IS NOT NULL AND ended_at IS NOT NULL "
            "AND duration_seconds IS NOT NULL AND size_bytes IS NOT NULL)",
            name="ready_is_described",
        ),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("proctoring_events.id", ondelete="RESTRICT")
    )
    exam_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exam_sessions.id", ondelete="RESTRICT")
    )
    recording_id: Mapped[uuid.UUID]
    camera_id: Mapped[str] = mapped_column(String(64))
    scope: Mapped[ClipScope] = mapped_column(str_enum(ClipScope, "clip_scope"))
    status: Mapped[ClipStatus] = mapped_column(
        str_enum(ClipStatus, "clip_status"), default=ClipStatus.PROCESSING
    )
    storage_key: Mapped[str | None] = mapped_column(String(STORAGE_KEY_LENGTH))
    started_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    marker_seconds: Mapped[float | None] = mapped_column(Float)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    failure_reason: Mapped[str | None] = mapped_column(String(500))
    note: Mapped[str | None] = mapped_column(String(300))
    purge_after: Mapped[datetime]
    purged_at: Mapped[datetime | None]
