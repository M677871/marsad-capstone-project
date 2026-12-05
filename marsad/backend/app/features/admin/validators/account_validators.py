"""Account rules: the request fields' checks (ValueError, for the DTOs) and the account
changes' refusals (APIError)."""

import re

from app.features.auth import MAX_PASSWORD_BYTES, password_too_long
from app.shared.errors import APIError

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


def require_email_not_taken(taken: bool) -> None:
    if taken:
        raise APIError(409, "email_taken", "Another account already signs in with this email")


def require_not_university_email(belongs_to_university_user: bool) -> None:
    if belongs_to_university_user:
        raise APIError(
            409,
            "email_of_university_user",
            "A university user signs in with this email. A platform account with the same "
            "email would stop them signing in, so choose another one.",
        )


def require_password_attempt_admitted(admitted: bool) -> None:
    """The limiter counts on arrival (D-SEC-1): asked before the password is checked."""
    if not admitted:
        raise APIError(429, "too_many_attempts", "Too many wrong passwords. Try again later.")


def require_current_password(correct: bool) -> None:
    if not correct:
        raise APIError(403, "wrong_password", "Your current password is not correct")


def require_a_change(name_given: bool, new_email: str | None) -> None:
    if not name_given and new_email is None:
        raise APIError(422, "nothing_to_change", "Provide a new name or a new email")


def tidy_display_name(value: str | None) -> str | None:
    if value is None:
        return None
    name = " ".join(value.split())
    return name or None
