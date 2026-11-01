"""HTTP byte ranges for the clip stream (RFC 9110 §14), as a pure function.

A browser seeking in a video asks for `Range: bytes=start-end`. One range per request is what
players send and all this serves: a request for several ranges, or a header this does not
understand, is answered with the whole file (RFC 9110 lets a server ignore Range). A range that
starts past the end of the file is the one case that is an error: 416, with the real size.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_SINGLE = re.compile(r"^\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class ByteRange:
    start: int
    #: Inclusive, as in Content-Range.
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
        return None  # several ranges, another unit, or nonsense: ignore Range, send everything
    first, last = match.group(1), match.group(2)
    if not first and not last:
        return None
    if not first:
        # "bytes=-500": the last 500 bytes.
        suffix = int(last)
        if suffix == 0:
            raise RangeNotSatisfiableError
        return ByteRange(start=max(0, size - suffix), end=size - 1)
    start = int(first)
    if start >= size:
        raise RangeNotSatisfiableError
    end = size - 1 if not last else min(int(last), size - 1)
    if end < start:
        return None  # "bytes=500-100" is invalid: ignore it
    return ByteRange(start=start, end=end)
