"""Notification delivery (plan §9.5).

The rule under test throughout: **nothing is ever recorded as sent when it was not.**

No SMTP server or Twilio account is contacted here. Two different things are being checked and
only one of them needs a network:

* **the decision** — what gets queued, to whom, with what text, exactly once, and what the log
  says afterwards. That is all verifiable locally and is where the bugs would be.
* **the transport** — that `aiosmtplib`/Twilio are actually called with the right arguments.
  Checked by substituting the transport at its own boundary, not by faking the result.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.core.enums import (
    NotificationChannel,
    NotificationStatus,
    NotificationType,
    RecipientType,
)
from app.core.notifications import outbox as notifications
from app.core.notifications.channels import (
    Channels,
    DeliveryError,
    EmailChannel,
    NotConfiguredError,
    WhatsAppChannel,
)
from app.core.notifications.templates import Message
from app.models import NotificationLog
from tests.conftest import make_settings

NOW = datetime(2026, 9, 21, 9, 0, tzinfo=UTC)
MESSAGE = Message(subject="Attendance warning", body="Dear Sara, you have reached 3 absences.")


def recipient(**overrides: Any) -> notifications.Recipient:
    return notifications.Recipient(
        type=RecipientType.STUDENT,
        id=overrides.pop("id", uuid.uuid4()),
        name="Sara Nassar",
        email=overrides.pop("email", "sara@u1.example"),
        phone=overrides.pop("phone", "+96170123456"),
    )


def settings_with(**overrides: Any) -> Settings:
    return make_settings(**overrides)


# -- what a channel says when it cannot send ------------------------------------------------------


async def test_email_without_configuration_refuses_by_name() -> None:
    channel = EmailChannel(settings_with())
    assert channel.configured is False
    assert "SMTP_HOST" in channel.missing()
    with pytest.raises(NotConfiguredError, match="SMTP_HOST"):
        await channel.send(to="sara@u1.example", message=MESSAGE)


async def test_whatsapp_without_configuration_names_every_missing_setting() -> None:
    channel = WhatsAppChannel(settings_with())
    assert channel.configured is False
    missing = channel.missing()
    assert "TWILIO_ACCOUNT_SID" in missing
    assert "TWILIO_AUTH_TOKEN" in missing
    assert "TWILIO_WHATSAPP_FROM" in missing
    with pytest.raises(NotConfiguredError):
        await channel.send(to="+96170123456", message=MESSAGE)


async def test_a_partly_configured_channel_is_not_configured() -> None:
    """A SID with no auth token cannot send, and must not claim it can."""
    channel = WhatsAppChannel(settings_with(twilio_account_sid="AC123"))
    assert channel.configured is False
    assert "TWILIO_AUTH_TOKEN" in channel.missing()


async def test_a_recipient_with_no_address_is_a_failure_not_a_skip() -> None:
    channel = EmailChannel(settings_with(smtp_host="localhost", smtp_from="mrsad@example.com"))
    assert channel.configured is True
    with pytest.raises(DeliveryError, match="no email address on file"):
        await channel.send(to="", message=MESSAGE)


async def test_a_phone_number_that_is_not_e164_is_refused_before_calling_twilio() -> None:
    channel = WhatsAppChannel(
        settings_with(
            twilio_account_sid="AC123",
            twilio_auth_token="secret-token",
            twilio_whatsapp_from="+14155238886",
        )
    )
    with pytest.raises(DeliveryError, match=r"E\.164") as refused:
        await channel.send(to="70123456", message=MESSAGE)
    # The number is already on the log row; the error text does not repeat it.
    assert "70123456" not in str(refused.value)


# -- the log --------------------------------------------------------------------------------------


async def test_queue_writes_one_pending_row_per_channel(sessionmaker: Any) -> None:
    person = recipient()
    async with sessionmaker() as session:
        queued = await notifications.queue(
            session,
            type_=NotificationType.ABSENCE_WARNING,
            recipient=person,
            message=MESSAGE,
            scope="course:semester",
        )
        await session.commit()
        rows = list(await session.scalars(select(NotificationLog)))

    assert len(queued) == 2
    assert {row.channel for row in rows} == {
        NotificationChannel.EMAIL,
        NotificationChannel.WHATSAPP,
    }
    assert all(row.status is NotificationStatus.PENDING for row in rows)
    assert all(row.sent_at is None for row in rows)
    # The address is recorded as it was at the time, so a later change does not rewrite history.
    assert {row.recipient_address for row in rows} == {person.email, person.phone}


async def test_the_same_notice_is_never_queued_twice(sessionmaker: Any) -> None:
    """The dedupe key is what makes "exactly once" true, even across a retry or a race."""
    person = recipient()
    async with sessionmaker() as session:
        first = await notifications.queue(
            session,
            type_=NotificationType.ABSENCE_WARNING,
            recipient=person,
            message=MESSAGE,
            scope="course:semester",
        )
        await session.commit()
        second = await notifications.queue(
            session,
            type_=NotificationType.ABSENCE_WARNING,
            recipient=person,
            message=MESSAGE,
            scope="course:semester",
        )
        await session.commit()
        rows = list(await session.scalars(select(NotificationLog)))

    assert len(first) == 2
    assert second == [], "the second attempt creates nothing"
    assert len(rows) == 2


async def test_a_different_occurrence_is_a_different_notice(sessionmaker: Any) -> None:
    """A reminder for a later prompt must still go out — dedupe is per occurrence, not forever."""
    person = recipient()
    async with sessionmaker() as session:
        await notifications.queue(
            session,
            type_=NotificationType.DROP_REMINDER,
            recipient=person,
            message=MESSAGE,
            scope="prompt-1",
        )
        await notifications.queue(
            session,
            type_=NotificationType.DROP_REMINDER,
            recipient=person,
            message=MESSAGE,
            scope="prompt-2",
        )
        await session.commit()
        rows = list(await session.scalars(select(NotificationLog)))
    assert len(rows) == 4


async def test_an_unconfigured_channel_records_failed_with_the_reason(sessionmaker: Any) -> None:
    """The heart of it: no credentials means a `failed` row, never a `sent` one."""
    person = recipient()
    async with sessionmaker() as session:
        queued = await notifications.queue(
            session,
            type_=NotificationType.ABSENCE_WARNING,
            recipient=person,
            message=MESSAGE,
            scope="course:semester",
        )
        await session.commit()

    outcomes = await notifications.deliver(sessionmaker, Channels(settings_with()), queued, now=NOW)
    assert outcomes == [NotificationStatus.FAILED, NotificationStatus.FAILED]

    async with sessionmaker() as session:
        rows = list(await session.scalars(select(NotificationLog)))
    assert all(row.status is NotificationStatus.FAILED for row in rows)
    assert all(row.sent_at is None for row in rows)
    email = next(row for row in rows if row.channel is NotificationChannel.EMAIL)
    whatsapp = next(row for row in rows if row.channel is NotificationChannel.WHATSAPP)
    assert "SMTP_HOST" in email.error
    assert "TWILIO_ACCOUNT_SID" in whatsapp.error


async def test_a_successful_send_is_recorded_as_sent_with_a_timestamp(
    sessionmaker: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The transport is replaced at its own boundary; everything else is the real path."""
    sent: list[dict[str, Any]] = []

    async def fake_send(message: Any, **kwargs: Any) -> None:
        sent.append({"to": message["To"], "subject": message["Subject"], **kwargs})

    import aiosmtplib

    monkeypatch.setattr(aiosmtplib, "send", fake_send)

    person = recipient(phone=None)  # email only, so exactly one attempt succeeds
    async with sessionmaker() as session:
        queued = await notifications.queue(
            session,
            type_=NotificationType.ABSENCE_WARNING,
            recipient=person,
            message=MESSAGE,
            scope="course:semester",
        )
        await session.commit()

    channels = Channels(
        settings_with(smtp_host="localhost", smtp_port=1025, smtp_from="mrsad@example.com")
    )
    await notifications.deliver(sessionmaker, channels, queued, now=NOW)

    assert len(sent) == 1
    assert sent[0]["to"] == "sara@u1.example"
    assert sent[0]["hostname"] == "localhost"
    assert sent[0]["port"] == 1025

    async with sessionmaker() as session:
        rows = list(await session.scalars(select(NotificationLog)))
    email = next(row for row in rows if row.channel is NotificationChannel.EMAIL)
    whatsapp = next(row for row in rows if row.channel is NotificationChannel.WHATSAPP)
    assert email.status is NotificationStatus.SENT
    assert email.sent_at == NOW
    assert email.error is None
    # WhatsApp failed rather than being skipped. It reports the channel being unconfigured
    # before the missing phone number, which is the useful order: telling somebody "no phone on
    # file" when Twilio was never set up would send them to fix the wrong thing.
    assert whatsapp.status is NotificationStatus.FAILED
    assert "whatsapp is not configured" in whatsapp.error


async def test_a_refused_send_is_recorded_as_failed_with_the_providers_words(
    sessionmaker: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def refuse(message: Any, **kwargs: Any) -> None:
        raise ConnectionRefusedError("nothing is listening on port 1025")

    import aiosmtplib

    monkeypatch.setattr(aiosmtplib, "send", refuse)

    async with sessionmaker() as session:
        queued = await notifications.queue(
            session,
            type_=NotificationType.ABSENCE_WARNING,
            recipient=recipient(phone=None),
            message=MESSAGE,
            scope="course:semester",
        )
        await session.commit()

    channels = Channels(settings_with(smtp_host="localhost", smtp_from="mrsad@example.com"))
    await notifications.deliver(sessionmaker, channels, queued, now=NOW)

    async with sessionmaker() as session:
        row = await session.scalar(
            select(NotificationLog).where(NotificationLog.channel == NotificationChannel.EMAIL)
        )
    assert row.status is NotificationStatus.FAILED
    assert row.sent_at is None
    assert "nothing is listening on port 1025" in row.error


async def test_one_channel_failing_does_not_stop_the_other(
    sessionmaker: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_send(message: Any, **kwargs: Any) -> None:
        return None

    import aiosmtplib

    monkeypatch.setattr(aiosmtplib, "send", fake_send)

    async with sessionmaker() as session:
        queued = await notifications.queue(
            session,
            type_=NotificationType.ABSENCE_WARNING,
            recipient=recipient(),
            message=MESSAGE,
            scope="course:semester",
        )
        await session.commit()

    # Email configured, WhatsApp not.
    channels = Channels(settings_with(smtp_host="localhost", smtp_from="mrsad@example.com"))
    outcomes = await notifications.deliver(sessionmaker, channels, queued, now=NOW)
    assert outcomes == [NotificationStatus.SENT, NotificationStatus.FAILED]


async def test_channel_status_reports_what_is_missing() -> None:
    channels = Channels(settings_with(smtp_host="localhost", smtp_from="mrsad@example.com"))
    assert channels.email.configured is True
    assert channels.email.missing() == " not set"  # nothing absent
    assert channels.whatsapp.configured is False
    assert "TWILIO_ACCOUNT_SID" in channels.whatsapp.missing()


async def test_a_configured_channel_with_no_address_says_so(
    sessionmaker: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Distinct from "not configured": Twilio is ready, this student simply has no phone."""

    async def fake_send(message: Any, **kwargs: Any) -> None:
        return None

    import aiosmtplib

    monkeypatch.setattr(aiosmtplib, "send", fake_send)

    async with sessionmaker() as session:
        queued = await notifications.queue(
            session,
            type_=NotificationType.ABSENCE_WARNING,
            recipient=recipient(phone=None),
            message=MESSAGE,
            scope="course:semester",
        )
        await session.commit()

    channels = Channels(
        settings_with(
            smtp_host="localhost",
            smtp_from="mrsad@example.com",
            twilio_account_sid="AC123",
            twilio_auth_token="secret-token-value",
            twilio_whatsapp_from="+14155238886",
        )
    )
    await notifications.deliver(sessionmaker, channels, queued, now=NOW)

    async with sessionmaker() as session:
        row = await session.scalar(
            select(NotificationLog).where(NotificationLog.channel == NotificationChannel.WHATSAPP)
        )
    assert row.status is NotificationStatus.FAILED
    assert "no whatsapp address on file" in row.error
