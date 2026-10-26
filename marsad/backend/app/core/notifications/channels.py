"""Email (SMTP) and WhatsApp (Twilio) delivery (plan §9.5).

Both are the real integrations — `aiosmtplib` and the Twilio REST SDK. Neither is mocked or
simulated anywhere in the application: if a channel cannot send, it says so and the attempt is
recorded as **failed**.

The rule these classes exist to enforce (root CLAUDE.md, "External services fail loudly"):

> **Nothing is ever reported as sent when it was not.**

So there are exactly two outcomes from `send()`: it returns (the provider accepted the message)
or it raises `DeliveryError` with a reason a human can act on. There is no third "well, we tried"
state, and a missing credential is a `DeliveryError` like any other failure — not a silent skip.
"""

from __future__ import annotations

import asyncio
import logging
import re
from abc import ABC, abstractmethod
from email.message import EmailMessage

from app.core.config import Settings
from app.core.notifications.templates import Message

logger = logging.getLogger("app.notifications")

E164 = re.compile(r"^\+[1-9]\d{6,14}$")


class DeliveryError(Exception):
    """A notification could not be delivered. The message is written for the log and the UI."""


class NotConfiguredError(DeliveryError):
    """The channel has no credentials. A distinct type so the UI can say "not set up" rather
    than "failed", while the log still records a failure either way."""


class Channel(ABC):
    name: str

    @property
    @abstractmethod
    def configured(self) -> bool:
        """Whether this channel could send anything at all."""

    @abstractmethod
    def missing(self) -> str:
        """Which settings are absent — named exactly, so nobody has to guess."""

    @abstractmethod
    async def send(self, *, to: str, message: Message) -> None:
        """Deliver, or raise `DeliveryError`."""

    def require_ready(self, to: str | None) -> str:
        """Common checks: configured, and a recipient address that exists."""
        if not self.configured:
            raise NotConfiguredError(f"{self.name} is not configured: {self.missing()}")
        if not to:
            raise DeliveryError(f"no {self.name} address on file for this recipient")
        return to


class EmailChannel(Channel):
    name = "email"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @property
    def configured(self) -> bool:
        return bool(self._settings.smtp_host and self._settings.smtp_from)

    def missing(self) -> str:
        absent = [
            name
            for name, value in (
                ("SMTP_HOST", self._settings.smtp_host),
                ("SMTP_FROM", self._settings.smtp_from),
            )
            if not value
        ]
        return ", ".join(absent) + " not set"

    async def send(self, *, to: str, message: Message) -> None:
        import aiosmtplib

        address = self.require_ready(to)
        mail = EmailMessage()
        mail["From"] = self._settings.smtp_from
        mail["To"] = address
        mail["Subject"] = message.subject
        mail.set_content(message.body)

        password = self._settings.smtp_password.get_secret_value()
        try:
            await aiosmtplib.send(
                mail,
                hostname=self._settings.smtp_host,
                port=self._settings.smtp_port,
                start_tls=self._settings.smtp_starttls or None,
                username=self._settings.smtp_username or None,
                password=password or None,
                timeout=self._settings.smtp_timeout_seconds,
            )
        except Exception as exc:
            # Includes an unreachable host, a refused login and a rejected recipient. The
            # provider's own words are more useful than anything we could paraphrase.
            raise DeliveryError(f"SMTP refused the message: {type(exc).__name__}: {exc}") from exc


class WhatsAppChannel(Channel):
    name = "whatsapp"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @property
    def configured(self) -> bool:
        return bool(
            self._settings.twilio_account_sid
            and self._settings.twilio_auth_token.get_secret_value()
            and self._settings.twilio_whatsapp_from
        )

    def missing(self) -> str:
        absent = [
            name
            for name, value in (
                ("TWILIO_ACCOUNT_SID", self._settings.twilio_account_sid),
                ("TWILIO_AUTH_TOKEN", self._settings.twilio_auth_token.get_secret_value()),
                ("TWILIO_WHATSAPP_FROM", self._settings.twilio_whatsapp_from),
            )
            if not value
        ]
        return ", ".join(absent) + " not set"

    async def send(self, *, to: str, message: Message) -> None:
        from twilio.rest import Client

        number = self.require_ready(to)
        if not E164.match(number):
            # The number itself is already on the log row (recipient_address); it is not repeated
            # into an error string that could be copied or logged elsewhere.
            raise DeliveryError(
                "the phone number on file is not in E.164 format (expected +<country><number>); "
                "correct it in the SIS"
            )

        def deliver() -> str:
            client = Client(
                self._settings.twilio_account_sid,
                self._settings.twilio_auth_token.get_secret_value(),
            )
            sent = client.messages.create(
                from_=f"whatsapp:{self._settings.twilio_whatsapp_from}",
                to=f"whatsapp:{number}",
                body=message.body,
            )
            return str(sent.sid)

        try:
            # The Twilio SDK is synchronous, so it goes to a thread rather than blocking the
            # event loop for the length of an HTTP round trip.
            sid = await asyncio.wait_for(
                asyncio.to_thread(deliver), timeout=self._settings.twilio_timeout_seconds
            )
        except TimeoutError as exc:
            raise DeliveryError("Twilio did not respond in time") from exc
        except Exception as exc:
            raise DeliveryError(f"Twilio refused the message: {type(exc).__name__}: {exc}") from exc
        logger.info("whatsapp message %s accepted by Twilio", sid)


class Channels:
    """The channels this application has, and what it can honestly say about them."""

    def __init__(self, settings: Settings) -> None:
        self.email = EmailChannel(settings)
        self.whatsapp = WhatsAppChannel(settings)

    def __iter__(self):  # type: ignore[no-untyped-def]
        return iter((self.email, self.whatsapp))

    def by_name(self, name: str) -> Channel:
        return {"email": self.email, "whatsapp": self.whatsapp}[name]

    def warn_about_unconfigured(self) -> None:
        """Said once at startup, so nobody discovers it from an absent warning letter."""
        for channel in self:
            if not channel.configured:
                logger.warning(
                    "%s notifications are DISABLED: %s. Attempts will be logged as failed.",
                    channel.name,
                    channel.missing(),
                )
