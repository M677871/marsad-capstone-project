from __future__ import annotations

import re
from dataclasses import dataclass

_SINGLE = re.compile(r"^\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class ByteRange:
    start: int
    end: int

    @property
    def length(self) -> int:
        return self.end - self.start + 1

    def content_range(self, size: int) -> str:
        return f"bytes {self.start}-{self.end}/{size}"


class RangeNotSatisfiableError(Exception):
    """416: the range starts at or past the end of the file."""


def parse_range(header: str | None, size: int) -> ByteRange | None:
    """The single range the client asked for, clamped to the file; None means "send it all"."""
    if header is None or size <= 0:
        return None
    match = _SINGLE.match(header)
    if match is None:
        return None
    first, last = match.group(1), match.group(2)
    if not first and not last:
        return None
    if not first:
        suffix = int(last)
        if suffix == 0:
            raise RangeNotSatisfiableError
        return ByteRange(start=max(0, size - suffix), end=size - 1)
    start = int(first)
    if start >= size:
        raise RangeNotSatisfiableError
    end = size - 1 if not last else min(int(last), size - 1)
    if end < start:
        return None
    return ByteRange(start=start, end=end)
