"""Persistence, gap tolerance and cooldown: when a seat's condition becomes a proctoring event.

The rules it applies, and why, are in `proctoring/rules.py`.

`clear_after` is an option (`WatcherConfig.clear_after`, off). Without it a condition only ends
after `gap_tolerance` seconds with no sighting, because a frame that says nothing about a seat
cannot be told from a dropped frame. With it, the caller also says which (seat, condition) pairs
the frame *checked* (`checks.seat_keys`), and a condition that was checked and found clear for
`clear_after` seconds ends at once.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mrsad_ml.config import Durations, WatcherConfig
from mrsad_ml.proctoring.events import EventType
from mrsad_ml.proctoring.rules import Observation


@dataclass
class _Condition:
    """One (seat, type) pair being watched."""

    started_at: datetime
    last_seen: datetime
    best_confidence: float
    opened: bool = False
    frames: int = 1


@dataclass(frozen=True)
class EventOpened:
    student_id: uuid.UUID | None
    event_type: EventType
    confidence: float
    started_at: datetime
    #: How long the condition had already held when it opened.
    held_seconds: float


@dataclass(frozen=True)
class EventClosed:
    student_id: uuid.UUID | None
    event_type: EventType
    ended_at: datetime


@dataclass(frozen=True)
class FrameOutcome:
    opened: list[EventOpened] = field(default_factory=list)
    closed: list[EventClosed] = field(default_factory=list)
    #: Conditions being watched but not yet long enough to count.
    pending: int = 0


class ProctoringWatcher:
    """Per exam session: what is currently true, for how long, and what has been reported.

    Lives in the API process alongside the seat map. Not persisted — a restart loses the
    part-formed conditions, which is the right trade: a half-observed condition is not evidence,
    and re-observing takes seconds.
    """

    def __init__(
        self,
        durations: Durations | None = None,
        *,
        # A gap longer than this means the condition stopped rather than a frame being dropped.
        # At 2-7 fps a two-second gap is ordinary; five seconds is not.
        gap_tolerance: float = WatcherConfig.gap_tolerance,
        clear_after: float | None = WatcherConfig.clear_after,
    ) -> None:
        self.durations = durations or Durations()
        self.gap_tolerance = timedelta(seconds=gap_tolerance)
        self.clear_after = timedelta(seconds=clear_after) if clear_after is not None else None
        self._watching: dict[tuple[uuid.UUID | None, EventType], _Condition] = {}
        self._quiet_until: dict[tuple[uuid.UUID | None, EventType], datetime] = {}
        #: When each watched condition was first checked and found clear, since it was last seen.
        self._clear_since: dict[tuple[uuid.UUID | None, EventType], datetime] = {}

    def observe(
        self,
        observations: list[Observation],
        *,
        now: datetime,
        evaluated: Collection[tuple[uuid.UUID | None, EventType]] | None = None,
    ) -> FrameOutcome:
        """Feed one frame's findings; get back what opened and what closed.

        `evaluated` (optional) is every (student, condition) this frame checked; only
        `clear_after` uses it.
        """
        opened: list[EventOpened] = []
        closed: list[EventClosed] = []
        present = {(item.student_id, item.event_type) for item in observations}

        for item in observations:
            key = (item.student_id, item.event_type)
            self._clear_since.pop(key, None)
            quiet_until = self._quiet_until.get(key)
            if quiet_until is not None and now < quiet_until:
                continue

            condition = self._watching.get(key)
            if condition is None or now - condition.last_seen > self.gap_tolerance:
                # Either new, or the condition lapsed and this is a fresh occurrence.
                self._watching[key] = _Condition(
                    started_at=now, last_seen=now, best_confidence=item.confidence
                )
                continue

            condition.last_seen = now
            condition.frames += 1
            condition.best_confidence = max(condition.best_confidence, item.confidence)
            held = (now - condition.started_at).total_seconds()
            if not condition.opened and held >= self.durations.for_type(item.event_type):
                condition.opened = True
                opened.append(
                    EventOpened(
                        student_id=item.student_id,
                        event_type=item.event_type,
                        confidence=condition.best_confidence,
                        started_at=condition.started_at,
                        held_seconds=held,
                    )
                )

        # Anything being watched that this frame did not see, and that has been quiet longer
        # than the tolerance, has stopped.
        for key, condition in list(self._watching.items()):
            if key in present:
                continue
            if now - condition.last_seen <= self.gap_tolerance and not self._cleared(key, evaluated, now):
                continue
            if condition.opened:
                closed.append(
                    EventClosed(student_id=key[0], event_type=key[1], ended_at=condition.last_seen)
                )
                self._quiet_until[key] = now + timedelta(seconds=self.durations.cooldown)
            del self._watching[key]
            self._clear_since.pop(key, None)

        return FrameOutcome(
            opened=opened,
            closed=closed,
            pending=sum(1 for c in self._watching.values() if not c.opened),
        )

    def _cleared(
        self,
        key: tuple[uuid.UUID | None, EventType],
        evaluated: Collection[tuple[uuid.UUID | None, EventType]] | None,
        now: datetime,
    ) -> bool:
        """With `clear_after` on: has this frame's check found the condition clear for long enough?"""
        if self.clear_after is None or evaluated is None or key not in evaluated:
            return False
        since = self._clear_since.setdefault(key, now)
        return now - since >= self.clear_after

    def close_all(self, *, now: datetime) -> list[EventClosed]:
        """The exam ended: close whatever was still open."""
        closed = [
            EventClosed(student_id=key[0], event_type=key[1], ended_at=condition.last_seen)
            for key, condition in self._watching.items()
            if condition.opened
        ]
        self._watching.clear()
        self._clear_since.clear()
        return closed

    def is_open(self, student_id: uuid.UUID | None, event_type: EventType) -> bool:
        condition = self._watching.get((student_id, event_type))
        return condition is not None and condition.opened
