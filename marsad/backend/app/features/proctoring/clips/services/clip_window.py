from __future__ import annotations

import itertools
import math
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from app.features.proctoring.clips.enums.clip_enums import ClipScope
from app.features.proctoring.clips.services.ports import Crop
from app.features.proctoring.enums.proctoring_enums import ProctoringReviewStatus

if TYPE_CHECKING:
    from app.shared.config import Settings

Box = tuple[float, float, float, float]

MIN_CROP_PIXELS = 16


@dataclass(frozen=True)
class ClipPolicy:
    pre_roll: timedelta
    post_roll: timedelta
    max_length: timedelta
    fps: int
    scope: ClipScope
    zone_margin: float

    @classmethod
    def from_settings(cls, settings: Settings) -> ClipPolicy:
        return cls(
            pre_roll=timedelta(seconds=settings.clip_pre_roll_seconds),
            post_roll=timedelta(seconds=settings.clip_post_roll_seconds),
            max_length=timedelta(seconds=settings.clip_max_seconds),
            fps=settings.clip_fps,
            scope=ClipScope(settings.clip_scope),
            zone_margin=settings.clip_zone_margin,
        )


def buffer_horizon(policy: ClipPolicy, *, longest_persistence: float, margin: float) -> timedelta:
    """How far back each camera's buffer must reach."""
    return policy.pre_roll + timedelta(seconds=longest_persistence + margin)


@dataclass(frozen=True)
class Moment:
    """One event's part in a recording."""

    event_id: uuid.UUID
    event_type: str
    began_at: datetime
    cleared_at: datetime | None = None


@dataclass(frozen=True)
class Window:
    start: datetime
    cap: datetime
    end: datetime | None

    @property
    def deadline(self) -> datetime:
        """The last instant this recording could still need frames for."""
        return self.end if self.end is not None else self.cap

    def is_due(self, now: datetime) -> bool:
        """Every frame it needs has arrived (or the cap has been reached)."""
        return now >= self.deadline


def window_for(moments: Sequence[Moment], policy: ClipPolicy) -> Window:
    if not moments:
        raise ValueError("a recording has at least one moment")
    start = min(moment.began_at for moment in moments) - policy.pre_roll
    cap = start + policy.max_length
    if any(moment.cleared_at is None for moment in moments):
        return Window(start=start, cap=cap, end=None)
    cleared = max(moment.cleared_at for moment in moments if moment.cleared_at is not None)
    return Window(start=start, cap=cap, end=min(cleared + policy.post_roll, cap))


def can_join(moments: Sequence[Moment], new: Moment, policy: ClipPolicy) -> bool:
    """Does `new` belong in the recording that `moments` already make up?"""
    current = window_for(moments, policy)
    if new.began_at - policy.pre_roll > current.deadline:
        return False
    merged = window_for([*moments, new], policy)
    newest = max(moment.began_at for moment in [*moments, new])
    return newest + policy.post_roll <= merged.cap


@dataclass(frozen=True)
class FramePlan:
    """Which input frame each output frame shows, at a constant rate."""

    start: datetime
    end: datetime
    indices: tuple[int, ...]
    fps: int

    @property
    def duration_seconds(self) -> float:
        return len(self.indices) / self.fps


def plan_frames(
    received: Sequence[datetime], *, start: datetime, end: datetime, fps: int
) -> FramePlan:
    """Resample frames that arrived whenever they arrived onto a constant frame rate."""
    if not received:
        raise ValueError("no frames to plan")
    if fps < 1:
        raise ValueError("fps must be at least 1")
    if any(later < earlier for earlier, later in itertools.pairwise(received)):
        raise ValueError("frames must be in the order they arrived")

    step = timedelta(seconds=1 / fps)
    first = max(start, received[0])
    count = max(1, math.ceil((end - first) / step - 1e-9))

    indices: list[int] = []
    current = 0
    for k in range(count):
        instant = first + k * step
        while current + 1 < len(received) and received[current + 1] <= instant:
            current += 1
        indices.append(current)
    return FramePlan(start=first, end=first + count * step, indices=tuple(indices), fps=fps)


def marker_seconds(began_at: datetime, plan_start: datetime, duration_seconds: float) -> float:
    """Where a moment sits in the finished video: its own beginning, measured from frame 0."""
    offset = (began_at - plan_start).total_seconds()
    return round(min(max(offset, 0.0), duration_seconds), 3)


def crop_for(zone: Box, *, frame_width: int, frame_height: int, margin: float) -> Crop | None:
    """The seat zone plus a generous margin, clamped to the frame, in even whole pixels."""
    x1, y1, x2, y2 = zone
    width, height = x2 - x1, y2 - y1
    if width <= 0 or height <= 0 or frame_width < 2 or frame_height < 2:
        return None
    left = max(0.0, x1 - width * margin)
    top = max(0.0, y1 - height * margin)
    right = min(float(frame_width), x2 + width * margin)
    bottom = min(float(frame_height), y2 + height * margin)

    def even_down(value: float) -> int:
        return math.floor(value) // 2 * 2

    crop_x, crop_y = even_down(left), even_down(top)
    crop_width = even_down(min(math.ceil(right), frame_width) - crop_x)
    crop_height = even_down(min(math.ceil(bottom), frame_height) - crop_y)
    if crop_width < MIN_CROP_PIXELS or crop_height < MIN_CROP_PIXELS:
        return None
    return Crop(x=crop_x, y=crop_y, width=crop_width, height=crop_height)


def jpeg_dimensions(data: bytes) -> tuple[int, int] | None:
    """(width, height) from a JPEG's frame header, without decoding the image."""
    if data[:2] != b"\xff\xd8":
        return None
    position = 2
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            return None
        marker = data[position + 1]
        if marker == 0xFF:
            position += 1
            continue
        if marker == 0x01 or 0xD0 <= marker <= 0xD8:
            position += 2
            continue
        length = int.from_bytes(data[position + 2 : position + 4], "big")
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if position + 9 > len(data):
                return None
            height = int.from_bytes(data[position + 5 : position + 7], "big")
            width = int.from_bytes(data[position + 7 : position + 9], "big")
            return (width, height) if width and height else None
        if marker == 0xDA or length < 2:
            return None
        position += 2 + length
    return None


@dataclass(frozen=True)
class Retention:
    """How long evidence is kept."""

    dismissed: timedelta
    kept: timedelta

    @classmethod
    def from_settings(cls, settings: Settings) -> Retention:
        return cls(
            dismissed=timedelta(days=settings.clip_retention_dismissed_days),
            kept=timedelta(days=settings.clip_retention_kept_days),
        )


def purge_after(
    review_status: ProctoringReviewStatus,
    *,
    recorded_at: datetime,
    reviewed_at: datetime | None,
    retention: Retention,
) -> datetime:
    """When a clip's evidence is deleted, given what a person decided about its event."""
    if review_status is ProctoringReviewStatus.UNREVIEWED or reviewed_at is None:
        return recorded_at + retention.kept
    if review_status is ProctoringReviewStatus.DISMISSED:
        return reviewed_at + retention.dismissed
    return reviewed_at + retention.kept
