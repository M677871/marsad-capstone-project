"""Evidence clip request/response models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Self

from pydantic import Field

from app.core.enums import ClipScope, ClipStatus
from app.core.schemas import APIModel

if TYPE_CHECKING:
    from app.features.proctoring.clips.service import ClipView


class ClipSummary(APIModel):
    """What an event row needs to show: the clip's state, and whether this viewer may watch it."""

    id: uuid.UUID
    status: ClipStatus
    #: False for an instructor of another section in a shared hall: the flag is visible to them,
    #: the video of somebody else's student is not.
    can_watch: bool
    scope: ClipScope
    started_at: datetime | None
    ended_at: datetime | None
    duration_seconds: float | None
    #: Where the flagged moment sits in the video, in seconds from its start (the marker).
    marker_seconds: float | None
    #: When the retention purge deletes it (recomputed on every review).
    purge_after: datetime
    purged_at: datetime | None
    #: Why it could not be made (status `failed`).
    failure_reason: str | None
    #: Anything to know about a clip that was made, e.g. that it ended early.
    note: str | None

    @classmethod
    def summarise(cls, view: ClipView) -> Self:
        clip = view.clip
        return cls(
            id=clip.id,
            status=clip.status,
            can_watch=view.can_watch,
            scope=clip.scope,
            started_at=clip.started_at,
            ended_at=clip.ended_at,
            duration_seconds=clip.duration_seconds,
            marker_seconds=clip.marker_seconds,
            purge_after=clip.purge_after,
            purged_at=clip.purged_at,
            failure_reason=clip.failure_reason,
            note=clip.note,
        )


class ClipResponse(ClipSummary):
    event_id: uuid.UUID
    exam_id: uuid.UUID
    size_bytes: int | None
    #: The authenticated, Range-capable stream. Requires the same bearer token as every API
    #: call; it is not a shareable link.
    stream_path: str

    @classmethod
    def from_view(cls, view: ClipView, *, exam_id: uuid.UUID, stream_path: str) -> Self:
        summary = ClipSummary.summarise(view)
        return cls(
            **summary.model_dump(),
            event_id=view.clip.event_id,
            exam_id=exam_id,
            size_bytes=view.clip.size_bytes,
            stream_path=stream_path,
        )


class FlagIncidentRequest(APIModel):
    """ "Flag incident": a seat (student_id) or a whole camera (camera_id), or a seat on a
    particular camera (both)."""

    student_id: uuid.UUID | None = None
    camera_id: str | None = Field(default=None, min_length=1, max_length=64)
    #: What the instructor saw, for whoever reviews it. Optional.
    note: str | None = Field(default=None, max_length=500)


class CameraFeedResponse(APIModel):
    """A camera streaming into this exam right now, so an instructor can flag it."""

    camera_id: str
    label: str


class ClipPolicyResponse(APIModel):
    """What is recorded and for how long — shown on the exam start screen, never hard-coded."""

    enabled: bool
    #: False when clips are on but ffmpeg is missing: every clip would fail, and the UI says so.
    encoder_available: bool
    scope: ClipScope
    pre_roll_seconds: float
    post_roll_seconds: float
    max_seconds: float
    #: DEFAULTS awaiting the university's sign-off (docs/PROGRESS.md, evidence clips).
    retention_dismissed_days: int
    retention_kept_days: int
