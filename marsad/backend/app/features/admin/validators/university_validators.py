"""Rules for onboarding and updating a university. Pure: no database, no network."""

from functools import cache
from zoneinfo import available_timezones


@cache
def _known_timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def is_valid_timezone(name: str) -> bool:
    return name in _known_timezones()


def check_timezone(value: str) -> str:
    if not is_valid_timezone(value):
        raise ValueError("must be an IANA timezone name, e.g. Asia/Beirut")
    return value


def require_an_update(timezone: str | None, is_active: bool | None) -> None:
    if timezone is None and is_active is None:
        raise ValueError("Provide at least one field to update")
