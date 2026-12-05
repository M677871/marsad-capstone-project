from __future__ import annotations

import asyncio
import logging
import re
from abc import ABC, abstractmethod
from email.message import EmailMessage

from app.features.notifications.services.message_templates import Message
from app.shared.config import Settings

logger = logging.getLogger("app.notifications")

E164 = re.compile(r"^\+[1-9]\d{6,14}$")


class DeliveryError(Exception):
    """A notification could not be delivered."""


class NotConfiguredError(DeliveryError):
    """The channel has no credentials."""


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
