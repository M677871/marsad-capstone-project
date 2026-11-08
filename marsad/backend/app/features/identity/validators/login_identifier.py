"""What can be a login identifier: an email address, the one identifier both kinds of account use.

The SIS looks university users up by email, trimmed and lower-cased (spec §3.4); Platform Admin
accounts are looked up by email the same way. Anything that cannot be an email address is nobody's,
and gets the same generic answer as a wrong password.
"""

import re

#: RFC 5321's limit on a forward path: nothing longer is anybody's address.
IDENTIFIER_MAX_LENGTH = 254
#: The SIS's own limit on a password (its login schema); longer cannot be anybody's.
PASSWORD_MAX_LENGTH = 128
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def normalise_identifier(raw: str) -> str | None:
    """The identifier as both account stores look it up, or None when it cannot be an account."""
    value = raw.strip().lower()
    # A control character (NUL above all, which Postgres refuses in text) is in nobody's address.
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        return None
    if not value or len(value) > IDENTIFIER_MAX_LENGTH or not _EMAIL.fullmatch(value):
        return None
    return value


def password_acceptable(password: str) -> bool:
    """False for a password no account can have (empty, or longer than the SIS allows)."""
    return 1 <= len(password) <= PASSWORD_MAX_LENGTH
