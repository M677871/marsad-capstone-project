"""The rules of an evidence clip, as pure functions: no clock of their own, no I/O, no database.

What a clip covers (the brief, and docs/ARCHITECTURE.md §8.10):

* **start** = the moment the condition *began* — the first frame where it held, which is the
  event's own `timestamp` — minus the pre-roll. Not the moment the persistence threshold
  confirmed it: a phone held for three seconds is evidence from its first second.
* **end** = the moment the condition *cleared*, plus the post-roll.
* **a hard cap** on the whole length, however long the condition goes on.
* **overlapping events** of the same student on the same camera share one clip.

Every time here is a server receive time, the same clock the proctoring watcher used to decide.
"""

from __future__ import annotations

import itertools
import math
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from app.core.enums import ClipScope, ProctoringReviewStatus
from app.features.proctoring.clips.services.ports import Crop

if TYPE_CHECKING:
    from app.core.config import Settings

Box = tuple[float, float, float, float]

#: The smallest crop worth encoding; anything thinner is a geometry mistake, not a seat.
MIN_CROP_PIXELS = 16


@dataclass(frozen=True)
class ClipPolicy:
    pre_roll: timedelta
    post_roll: timedelta
    max_length: timedelta
    fps: int
    scope: ClipScope
    #: Fraction of the seat zone's width/height added on each side of a zone crop.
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
    """How far back each camera's buffer must reach.

    An event is created only once its condition has held for its persistence threshold, and its
    clip starts a pre-roll *before* the condition began. So at the moment the longest check
    fires, the buffer must still hold `pre-roll + threshold` seconds — plus a margin for the
    frame that confirmed it arriving a little late.
    """
    return policy.pre_roll + timedelta(seconds=longest_persistence + margin)


# -- the window ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Moment:
    """One event's part in a recording."""

    event_id: uuid.UUID
    event_type: str
    #: When the condition began (the event's timestamp), or when the instructor pressed the flag.
    began_at: datetime
    #: When it cleared; None while it is still going on.
    cleared_at: datetime | None = None


@dataclass(frozen=True)
class Window:
    start: datetime
    #: `start` + the hard cap: the clip never runs past this, whatever is still happening.
    cap: datetime
    #: Once every moment has cleared: the last clear + post-roll, but never past the cap.
    #: None while any moment is still going on.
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
    """Does `new` belong in the recording that `moments` already make up?

    Two conditions, both about what a reviewer would see:

    1. **It overlaps.** The new event's own clip would start before this recording stops
       needing frames — otherwise they are two separate moments and get two clips.
    2. **It still fits.** In the merged clip, every moment — the newest included — keeps its
       post-roll inside the hard cap. A late event that would be cut off at its own beginning
       gets a clip of its own instead of a stub at the end of somebody else's.
    """
    current = window_for(moments, policy)
    if new.began_at - policy.pre_roll > current.deadline:
        return False
    merged = window_for([*moments, new], policy)
    newest = max(moment.began_at for moment in [*moments, new])
    return newest + policy.post_roll <= merged.cap


# -- resampling to a constant frame rate ---------------------------------------------------------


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
    """Resample frames that arrived whenever they arrived onto a constant frame rate.

    Output frame k is the instant `start + k/fps`, and it shows the **latest input frame
    received at or before that instant** (sample and hold): the video shows what the camera last
    sent, when it sent it, so a gap in the feed is a held picture rather than a jump in time.

    The clip starts at `start`, or at the first frame actually received if that is later — a
    camera that started late cannot supply pre-roll it never sent. It ends at `end`, holding the
    last picture until then; when the camera stopped early, the recorder passes an `end` just
    after its last frame, so time nobody filmed is never filled with a held picture.
    """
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


# -- spatial scope ---------------------------------------------------------------------------------


def crop_for(zone: Box, *, frame_width: int, frame_height: int, margin: float) -> Crop | None:
    """The seat zone plus a generous margin, clamped to the frame, in even whole pixels.

    Returns None when the zone does not describe a usable rectangle inside this frame — the
    caller then records the whole frame rather than an invented crop.
    """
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
    """(width, height) from a JPEG's frame header, without decoding the image.

    Walks the marker segments to the first SOF. Anything that is not a well-formed JPEG gives
    None, and the caller falls back to the whole frame.
    """
    if data[:2] != b"\xff\xd8":
        return None
    position = 2
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            return None
        marker = data[position + 1]
        if marker == 0xFF:  # fill byte
            position += 1
            continue
        if marker == 0x01 or 0xD0 <= marker <= 0xD8:  # markers with no length
            position += 2
            continue
        length = int.from_bytes(data[position + 2 : position + 4], "big")
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if position + 9 > len(data):
                return None
            height = int.from_bytes(data[position + 5 : position + 7], "big")
            width = int.from_bytes(data[position + 7 : position + 9], "big")
            return (width, height) if width and height else None
        if marker == 0xDA or length < 2:  # scan data before any frame header
            return None
        position += 2 + length
    return None


# -- retention -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Retention:
    """How long evidence is kept. DEFAULTS AWAIT THE UNIVERSITY'S SIGN-OFF (docs/PROGRESS.md)."""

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
    """When a clip's evidence is deleted, given what a person decided about its event.

    * unreviewed — `kept` after the event was recorded: nobody has looked yet;
    * confirmed  — `kept` after the confirmation;
    * dismissed  — `dismissed` after the dismissal: a flag a person rejected has no reason to
      keep video of a student for long.
    """
    if review_status is ProctoringReviewStatus.UNREVIEWED or reviewed_at is None:
        return recorded_at + retention.kept
    if review_status is ProctoringReviewStatus.DISMISSED:
        return reviewed_at + retention.dismissed
    return reviewed_at + retention.kept
