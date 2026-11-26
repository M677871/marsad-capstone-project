from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("app.ws")

MAX_QUEUED_EVENTS = 100


@dataclass(frozen=True)
class Event:
    type: str
    payload: dict[str, Any]
    section_ids: frozenset[uuid.UUID]
    university_id: uuid.UUID

    def as_message(self) -> dict[str, Any]:
        return {"type": self.type, **self.payload}


@dataclass(eq=False)
class Subscriber:
    university_id: uuid.UUID
    section_ids: frozenset[uuid.UUID]
    queue: asyncio.Queue[Event] = field(default_factory=lambda: asyncio.Queue(MAX_QUEUED_EVENTS))
    dropped: int = 0

    def wants(self, event: Event) -> bool:
        return self.university_id == event.university_id and bool(
            self.section_ids & event.section_ids
        )


class EventHub:
    """Fan-out to connected instructors and directors."""

    def __init__(self) -> None:
        self._subscribers: set[Subscriber] = set()

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    @contextlib.asynccontextmanager
    async def subscribe(
        self, *, university_id: uuid.UUID, section_ids: frozenset[uuid.UUID]
    ) -> AsyncIterator[Subscriber]:
        subscriber = Subscriber(university_id=university_id, section_ids=section_ids)
        self._subscribers.add(subscriber)
        try:
            yield subscriber
        finally:
            self._subscribers.discard(subscriber)

    def publish(self, event: Event) -> None:
        for subscriber in self._subscribers:
            if not subscriber.wants(event):
                continue
            try:
                subscriber.queue.put_nowait(event)
            except asyncio.QueueFull:
                subscriber.dropped += 1
                logger.warning(
                    "dropping %s for a subscriber that is not keeping up (%d dropped so far)",
                    event.type,
                    subscriber.dropped,
                )

    async def events(self, subscriber: Subscriber) -> AsyncIterator[Event]:
        while True:
            yield await subscriber.queue.get()
