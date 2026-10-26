"""Evidence clips and who watched them.

`proctoring_clips` holds one row per *event*: the clip as that event sees it. Overlapping events
for the same student on the same camera share one recording, so their rows share a
`recording_id` and, once encoded, one `storage_key` — one file, not two copies. A row keeps its
own `marker_seconds` (where its moment sits in the shared video) and its own `purge_after`,
because retention follows each event's review: a dismissed flag's evidence goes sooner than a
confirmed one's, and the file itself is deleted only when no row still needs it.

The database stores the storage key, never the video.
"""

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

from app.core.enums import ClipScope, ClipStatus, Role
from app.core.orm import ACTOR_ID_LENGTH, Base, CreatedAtMixin, UUIDPrimaryKeyMixin, str_enum

#: Long enough for "ab/<32 hex>.mp4" and for an object-store key later.
STORAGE_KEY_LENGTH = 200


class ProctoringClip(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A short video of one flagged moment, for an instructor to watch before deciding."""

    __tablename__ = "proctoring_clips"
    __table_args__ = (
        # One clip per event; a shared recording is several rows with one recording_id.
        UniqueConstraint("event_id"),
        Index("ix_proctoring_clips_recording_id", "recording_id"),
        Index("ix_proctoring_clips_storage_key", "storage_key"),
        # The scheduled purge: kept clips whose time is up.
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
    #: Shared by every event in one recording (overlapping events of one student, one camera).
    recording_id: Mapped[uuid.UUID]
    camera_id: Mapped[str] = mapped_column(String(64))
    scope: Mapped[ClipScope] = mapped_column(str_enum(ClipScope, "clip_scope"))
    status: Mapped[ClipStatus] = mapped_column(
        str_enum(ClipStatus, "clip_status"), default=ClipStatus.PROCESSING
    )
    #: Opaque and non-guessable; set only while the file exists (ClipStorage resolves it).
    storage_key: Mapped[str | None] = mapped_column(String(STORAGE_KEY_LENGTH))
    #: Server receive times of the first frame shown and the end of the last.
    started_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    #: Where this event's moment (the condition beginning, or the flag) sits in the video.
    marker_seconds: Mapped[float | None] = mapped_column(Float)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    failure_reason: Mapped[str | None] = mapped_column(String(500))
    #: Anything the reviewer must know about a clip that was made, e.g. that it ended early
    #: because the camera stopped. Never hidden behind a successful status.
    note: Mapped[str | None] = mapped_column(String(300))
    #: When the retention purge deletes this event's evidence (recomputed on every review).
    purge_after: Mapped[datetime]
    purged_at: Mapped[datetime | None]


class ProctoringClipAccess(UUIDPrimaryKeyMixin, Base):
    """One request for a clip's video: who, when, and which bytes (spec: log every playback)."""

    __tablename__ = "proctoring_clip_access_log"
    __table_args__ = (Index("ix_proctoring_clip_access_log_clip_at", "clip_id", "accessed_at"),)

    clip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("proctoring_clips.id", ondelete="RESTRICT")
    )
    #: SIS user id of the viewer (directors have no local row, so not a foreign key).
    accessed_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))
    accessed_by_role: Mapped[Role] = mapped_column(str_enum(Role, "clip_viewer_role"))
    accessed_at: Mapped[datetime]
    #: The bytes served, inclusive. The whole file when the request named no range.
    byte_start: Mapped[int] = mapped_column(BigInteger)
    byte_end: Mapped[int] = mapped_column(BigInteger)
