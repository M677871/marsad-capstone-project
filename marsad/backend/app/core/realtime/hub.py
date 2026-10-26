"""In-process pub/sub for live events (plan §7.3, D-RT-1).

One hub per application, held on `app.state`. Instructors and directors subscribe over
`/ws/events`; the camera and REST paths publish to it.

**Why in-process:** the tracking state, the frame queues and the subscribers all live in this
process already, so a broker would add an operational dependency without removing one. The cost
is that the API must run as a **single uvicorn worker** — with two workers, an event published
in one would never reach a subscriber in the other. That constraint is documented in
marsad/CLAUDE.md, and Redis pub/sub is the recorded upgrade path.

**Scoping:** every event names the sections it concerns, and a subscriber only receives events
for sections they can see. A student never subscribes at all; attendance events are about other
people.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("app.ws")

#: Dropped rather than buffered without limit: a subscriber that cannot keep up is better served
#: by losing intermediate updates than by growing a queue until the process dies. The UI reloads
#: the authoritative state from REST whenever it reconnects.
MAX_QUEUED_EVENTS = 100


@dataclass(frozen=True)
class Event:
    type: str
    payload: dict[str, Any]
    #: Sections this event is about; a subscriber sees it only if it can see one of them.
    section_ids: frozenset[uuid.UUID]
    university_id: uuid.UUID

    def as_message(self) -> dict[str, Any]:
        return {"type": self.type, **self.payload}


# eq=False keeps identity hashing: two instructors with identical scopes are still two
# different connections, and the hub holds them in a set.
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
        """Non-blocking by design: publishing happens on the request path, which must not wait
        on a slow WebSocket client."""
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
