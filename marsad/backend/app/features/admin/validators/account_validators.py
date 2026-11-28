import re

from app.core.auth import MAX_PASSWORD_BYTES, password_too_long

# The same rules the CLI applies to the first administrator (app/cli.py).
MIN_ACCOUNT_PASSWORD_LENGTH = 12
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalise_email(value: str) -> str:
    email = value.strip().lower()
    if not _EMAIL.match(email):
        raise ValueError("must be a valid email address")
    return email


def check_new_password(value: str) -> str:
    if len(value) < MIN_ACCOUNT_PASSWORD_LENGTH:
        raise ValueError(f"must be at least {MIN_ACCOUNT_PASSWORD_LENGTH} characters")
    if password_too_long(value):
        raise ValueError(f"must be at most {MAX_PASSWORD_BYTES} bytes")
    return value


def tidy_display_name(value: str | None) -> str | None:
    if value is None:
        return None
    name = " ".join(value.split())
    return name or None
