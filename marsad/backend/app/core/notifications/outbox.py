"""Recording and sending notifications (plan §9.5).

The order is deliberate and is the whole design:

1. **Write the log row first**, inside the caller's transaction, with `status=pending` and a
   `dedupe_key`. The unique constraint on that key is what makes "exactly once" true even if two
   requests race or a retry arrives.
2. **Commit.**
3. **Send afterwards**, and update the row to `sent` or `failed` with the reason.

Doing it this way means a crash between steps leaves a `pending` row — visible, and obviously
unfinished — rather than a message that was sent with no record, or a record of a message that
was never sent. The one thing that must never happen is a row saying `sent` when nothing left
the building.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit.models import NotificationLog
from app.core.enums import (
    NotificationChannel,
    NotificationStatus,
    NotificationType,
    RecipientType,
)
from app.core.notifications.channels import Channels, DeliveryError, NotConfiguredError
from app.core.notifications.templates import Message

if TYPE_CHECKING:
    from fastapi import BackgroundTasks

logger = logging.getLogger("app.notifications")


@dataclass(frozen=True)
class Recipient:
    type: RecipientType
    id: uuid.UUID
    name: str
    email: str | None
    phone: str | None

    def address_for(self, channel: NotificationChannel) -> str | None:
        return self.email if channel is NotificationChannel.EMAIL else self.phone


@dataclass(frozen=True)
class Queued:
    """A log row that has been written but not yet attempted."""

    log_id: uuid.UUID
    channel: NotificationChannel
    recipient: Recipient
    message: Message


def dedupe_key(
    *,
    type_: NotificationType,
    channel: NotificationChannel,
    recipient_id: uuid.UUID,
    scope: str,
) -> str:
    """Identifies one notice uniquely, so it cannot be sent twice.

    `scope` is whatever makes this occurrence distinct — for a warning letter, the student,
    course and semester; for a drop reminder, the prompt it answers. It deliberately does NOT
    include a timestamp: the point is that re-running the same decision produces the same key
    and the second insert is refused by the database.
    """
    return f"{type_.value}:{channel.value}:{recipient_id}:{scope}"


async def queue(
    session: AsyncSession,
    *,
    type_: NotificationType,
    recipient: Recipient,
    message: Message,
    scope: str,
    course_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
) -> list[Queued]:
    """Write one `pending` row per channel. Returns only the rows this call actually created.

    A duplicate (same dedupe key) is silently not re-created — that is the "exactly once"
    guarantee doing its job, not an error.
    """
    created: list[Queued] = []
    for channel in (NotificationChannel.EMAIL, NotificationChannel.WHATSAPP):
        key = dedupe_key(type_=type_, channel=channel, recipient_id=recipient.id, scope=scope)
        existing = await session.scalar(
            select(NotificationLog).where(NotificationLog.dedupe_key == key)
        )
        if existing is not None:
            logger.debug("notification %s already exists; not sending again", key)
            continue

        row = NotificationLog(
            recipient_type=recipient.type,
            recipient_id=recipient.id,
            recipient_address=recipient.address_for(channel),
            channel=channel,
            type=type_,
            status=NotificationStatus.PENDING,
            dedupe_key=key,
            related_course_id=course_id,
            related_student_id=student_id,
        )
        session.add(row)
        try:
            await session.flush()
        except IntegrityError:
            # Another transaction inserted the same key between the check and the flush.
            await session.rollback()
            continue
        created.append(Queued(log_id=row.id, channel=channel, recipient=recipient, message=message))
    return created


async def deliver(
    sessionmaker: async_sessionmaker[AsyncSession],
    channels: Channels,
    queued: list[Queued],
    *,
    now: datetime | None = None,
) -> list[NotificationStatus]:
    """Attempt each queued notification and record what actually happened.

    Runs after the caller has committed, so a delivery failure never rolls back the decision
    that produced it: an absence is still an absence even if the warning letter bounces.
    """
    outcomes: list[NotificationStatus] = []
    for item in queued:
        channel = channels.by_name(item.channel.value)
        error: str | None = None
        try:
            await channel.send(
                to=item.recipient.address_for(item.channel) or "", message=item.message
            )
        # The full reason goes into the notifications_log row, which is access-controlled and is
        # where an instructor looks. The application log gets only the row id and the KIND of
        # failure: a mail server's or Twilio's refusal quotes the recipient's address or number
        # back, and that must not end up in stdout.
        except NotConfiguredError as exc:
            error = str(exc)  # names the missing settings — never anything about a person
            logger.warning("notification %s not sent: %s", item.log_id, error)
        except DeliveryError as exc:
            error = str(exc)
            logger.warning(
                "notification %s failed on %s; the reason is recorded on its log row",
                item.log_id,
                item.channel.value,
            )
        except Exception as exc:  # a bug in a channel must not lose the audit row
            error = f"unexpected {type(exc).__name__}: {exc}"
            logger.error(
                "notification %s raised %s unexpectedly; the details are on its log row",
                item.log_id,
                type(exc).__name__,
            )

        status = NotificationStatus.FAILED if error else NotificationStatus.SENT
        outcomes.append(status)
        async with sessionmaker() as session:
            row = await session.get(NotificationLog, item.log_id)
            if row is None:  # pragma: no cover - the row was just committed
                continue
            row.status = status
            row.error = error
            row.sent_at = (now or datetime.now(UTC)) if status is NotificationStatus.SENT else None
            await session.commit()
    return outcomes


async def commit_and_deliver(
    session: AsyncSession,
    queued: list[Queued],
    *,
    sessionmaker: async_sessionmaker[AsyncSession],
    channels: Channels,
    background: BackgroundTasks | None = None,
) -> None:
    """Commit the caller's transaction, then deliver what it queued: steps 2 and 3 above.

    Every place that decides something people are told about ends with this, so the order
    cannot drift between them (refactor R1; D-EXAM-3 was a letter queued and never sent).
    Delivery starts only once the commit has succeeded, and not at all if it fails. A request
    passes its `background` tasks, so delivery runs after the response has gone; the ticker
    has no response to wait for, passes none, and waits for delivery here.
    """
    await session.commit()
    if not queued:
        return
    if background is None:
        await deliver(sessionmaker, channels, queued)
    else:
        background.add_task(deliver, sessionmaker, channels, queued)
