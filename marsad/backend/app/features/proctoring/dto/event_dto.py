"""Proctoring events and their review (spec §4.5)."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Literal, Self

from app.core.dto import APIModel
from app.core.enums import (
    ProctoringEventType,
    ProctoringReviewStatus,
)
from app.features.proctoring.clips.dto import ClipSummary

if TYPE_CHECKING:
    from app.features.proctoring.clips.services.clip_service import ClipView
    from app.features.proctoring.models import ProctoringEvent


class ProctoringEventResponse(APIModel):
    """A flag for review — never an accusation. `review_status` only a human may change."""

    id: uuid.UUID
    #: None when the detection could not be tied to a seat; the camera is recorded instead.
    student_id: uuid.UUID | None
    student_name: str | None
    camera_id: str
    event_type: ProctoringEventType
    #: None only for an instructor_flag: a person's judgement has no model confidence.
    confidence: float | None
    timestamp: datetime
    ended_at: datetime | None
    review_status: ProctoringReviewStatus
    reviewed_by: str | None
    reviewed_at: datetime | None
    details: dict[str, object]
    #: Who pressed "Flag incident" (instructor_flag only).
    flagged_by: str | None = None
    #: The evidence clip, if one was recorded. Absent for events from before clips existed.
    clip: ClipSummary | None = None

    @classmethod
    def from_event(
        cls, event: "ProctoringEvent", *, student_name: str | None, clip: "ClipView | None"
    ) -> Self:
        return cls(
            id=event.id,
            student_id=event.student_id,
            student_name=student_name,
            camera_id=event.camera_id,
            event_type=event.event_type,
            confidence=event.confidence,
            timestamp=event.timestamp,
            ended_at=event.ended_at,
            review_status=event.review_status,
            reviewed_by=event.reviewed_by,
            reviewed_at=event.reviewed_at,
            details=event.details or {},
            flagged_by=event.flagged_by,
            clip=ClipSummary.summarise(clip) if clip is not None else None,
        )


class ReviewEventRequest(APIModel):
    review_status: Literal["confirmed", "dismissed"]
