from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.notifications.enums.notification_enums import (
    NotificationChannel,
    NotificationStatus,
    NotificationType,
    RecipientType,
)
from app.features.notifications.models.notification_log import NotificationLog
from app.features.notifications.repositories import notification_log_repository
from app.features.notifications.services.channel_service import (
    Channels,
    DeliveryError,
    NotConfiguredError,
)
from app.features.notifications.services.message_templates import Message

logger = logging.getLogger("app.notifications")


class BackgroundRunner(Protocol):
    """What delivery after the response needs: FastAPI's BackgroundTasks, which callers pass."""

    def add_task(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> None: ...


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
    """Identifies one notice uniquely, so it cannot be sent twice."""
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
    """Write one `pending` row per channel."""
    created: list[Queued] = []
    for channel in (NotificationChannel.EMAIL, NotificationChannel.WHATSAPP):
        key = dedupe_key(type_=type_, channel=channel, recipient_id=recipient.id, scope=scope)
        existing = await notification_log_repository.by_dedupe_key(session, key)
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
            subject=message.subject,
            body=message.body,
        )
        notification_log_repository.add(session, row)
        try:
            await notification_log_repository.flush(session)
        except IntegrityError:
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
    """Attempt each queued notification and record what actually happened."""
    outcomes: list[NotificationStatus] = []
    for item in queued:
        channel = channels.by_name(item.channel.value)
        error: str | None = None
        try:
            await channel.send(
                to=item.recipient.address_for(item.channel) or "", message=item.message
            )
        except NotConfiguredError as exc:
            error = str(exc)
            logger.warning("notification %s not sent: %s", item.log_id, error)
        except DeliveryError as exc:
            error = str(exc)
            logger.warning(
                "notification %s failed on %s; the reason is recorded on its log row",
                item.log_id,
                item.channel.value,
            )
        except Exception as exc:
            error = f"unexpected {type(exc).__name__}: {exc}"
            logger.error(
                "notification %s raised %s unexpectedly; the details are on its log row",
                item.log_id,
                type(exc).__name__,
            )

        status = NotificationStatus.FAILED if error else NotificationStatus.SENT
        outcomes.append(status)
        async with sessionmaker() as session:
            row = await notification_log_repository.get(session, item.log_id)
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
    background: BackgroundRunner | None = None,
) -> None:
    """Commit the caller's transaction, then deliver what it queued: steps 2 and 3 above."""
    await session.commit()
    if not queued:
        return
    if background is None:
        await deliver(sessionmaker, channels, queued)
    else:
        background.add_task(deliver, sessionmaker, channels, queued)
