from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Self

from app.features.proctoring.clips.enums.clip_enums import ClipScope, ClipStatus
from app.shared.dto import APIModel

if TYPE_CHECKING:
    from app.features.proctoring.clips.services.clip_service import ClipView


class ClipSummary(APIModel):
    """What an event row needs to show: the clip's state, and whether this viewer may watch it."""

    id: uuid.UUID
    status: ClipStatus
    can_watch: bool
    scope: ClipScope
    started_at: datetime | None
    ended_at: datetime | None
    duration_seconds: float | None
    marker_seconds: float | None
    purge_after: datetime
    purged_at: datetime | None
    failure_reason: str | None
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


class ClipPolicyResponse(APIModel):
    """What is recorded and for how long — shown on the exam start screen, never hard-coded."""

    enabled: bool
    encoder_available: bool
    scope: ClipScope
    pre_roll_seconds: float
    post_roll_seconds: float
    max_seconds: float
    retention_dismissed_days: int
    retention_kept_days: int
