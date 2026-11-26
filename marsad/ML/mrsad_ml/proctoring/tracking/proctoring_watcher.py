from __future__ import annotations

import uuid
from collections.abc import Collection
from datetime import datetime, timedelta

from mrsad_ml.proctoring.config.durations import Durations
from mrsad_ml.proctoring.config.watcher_config import WatcherConfig
from mrsad_ml.proctoring.domain.event_types import EventType
from mrsad_ml.proctoring.domain.observation import Observation
from mrsad_ml.proctoring.domain.watcher_outcomes import EventClosed, EventOpened, FrameOutcome
from mrsad_ml.proctoring.tracking.watched_condition import WatchedCondition


class ProctoringWatcher:
    """Per exam session: what is currently true, for how long, and what has been reported."""

    def __init__(
        self,
        durations: Durations | None = None,
        *,
        gap_tolerance: float = WatcherConfig.gap_tolerance,
        clear_after: float | None = WatcherConfig.clear_after,
    ) -> None:
        self.durations = durations or Durations()
        self.gap_tolerance = timedelta(seconds=gap_tolerance)
        self.clear_after = timedelta(seconds=clear_after) if clear_after is not None else None
        self._watching: dict[tuple[uuid.UUID | None, EventType], WatchedCondition] = {}
        self._quiet_until: dict[tuple[uuid.UUID | None, EventType], datetime] = {}
        self._clear_since: dict[tuple[uuid.UUID | None, EventType], datetime] = {}

    def observe(
        self,
        observations: list[Observation],
        *,
        now: datetime,
        evaluated: Collection[tuple[uuid.UUID | None, EventType]] | None = None,
    ) -> FrameOutcome:
        """Feed one frame's findings; get back what opened and what closed."""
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
                self._watching[key] = WatchedCondition(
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

        for key, condition in list(self._watching.items()):
            if key in present:
                continue
            if now - condition.last_seen <= self.gap_tolerance and not self._cleared(
                key, evaluated, now
            ):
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
