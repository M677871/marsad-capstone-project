"""Settings group: notification channels."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings


class NotificationSettings(BaseSettings):
    """Email (SMTP) and WhatsApp (Twilio). Both are off until credentials are supplied."""

    # --- Notifications (Phase 7) ---------------------------------------------------------------
    # Both channels are OFF until credentials are supplied. Nothing is ever reported as sent
    # when it was not: a missing setting produces a `failed` row naming what is missing.
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = ""
    smtp_starttls: bool = True
    smtp_timeout_seconds: float = Field(default=20.0, gt=0)

    twilio_account_sid: str = ""
    twilio_auth_token: SecretStr = SecretStr("")
    # The Twilio WhatsApp sender, in E.164 (the "whatsapp:" prefix is added for you).
    twilio_whatsapp_from: str = ""
    twilio_timeout_seconds: float = Field(default=20.0, gt=0)
