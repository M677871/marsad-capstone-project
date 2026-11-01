"""The "HH:MM" times of an extra session. Pure: no database, no clock."""

from datetime import time

TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"


def require_end_after_start(start_time: str, end_time: str) -> None:
    """Both are "HH:MM" (TIME_PATTERN), so comparing the strings compares the times."""
    if end_time <= start_time:
        raise ValueError("end_time must be after start_time")


def parse_hhmm(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))
