import re

IDENTIFIER_MAX_LENGTH = 254
PASSWORD_MAX_LENGTH = 128
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def normalise_identifier(raw: str) -> str | None:
    """The identifier as both account stores look it up, or None when it cannot be an account."""
    value = raw.strip().lower()
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        return None
    if not value or len(value) > IDENTIFIER_MAX_LENGTH or not _EMAIL.fullmatch(value):
        return None
    return value


def password_acceptable(password: str) -> bool:
    """False for a password no account can have (empty, or longer than the SIS allows)."""
    return 1 <= len(password) <= PASSWORD_MAX_LENGTH
