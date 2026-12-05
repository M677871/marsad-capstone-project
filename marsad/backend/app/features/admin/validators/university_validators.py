"""University rules: the request fields' checks (ValueError, for the DTOs) and the onboarding
and lookup refusals (APIError)."""

from functools import cache
from typing import TYPE_CHECKING
from zoneinfo import available_timezones

from app.shared.errors import APIError

if TYPE_CHECKING:
    from app.features.reference import University


@cache
def _known_timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def is_valid_timezone(name: str) -> bool:
    return name in _known_timezones()


def check_timezone(value: str) -> str:
    if not is_valid_timezone(value):
        raise ValueError("must be an IANA timezone name, e.g. Asia/Beirut")
    return value


def require_not_onboarded(existing: "University | None") -> None:
    if existing is not None:
        raise APIError(409, "already_onboarded", "This university is already onboarded")


def found_university(university: "University | None") -> "University":
    if university is None:
        raise APIError(404, "not_found", "University not found")
    return university


def require_an_update(timezone: str | None, is_active: bool | None) -> None:
    if timezone is None and is_active is None:
        raise ValueError("Provide at least one field to update")
