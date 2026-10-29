"""The three small interfaces evidence clips are built on, and the values they exchange.

Everything else in this package depends on these, never on a concrete class:

* `FrameBuffer` — the last few seconds of one camera's frames, in memory.
* `ClipEncoder` — turns frames into a playable video file.
* `ClipStorage` — keeps that file under an opaque key, and serves byte ranges of it.

`runtime.py` is the one place that chooses the implementations (`RingFrameBuffer`,
`FfmpegClipEncoder`, `LocalClipStorage`). Moving clips to S3 or MinIO means writing one more
`ClipStorage` — `save` uploads, `size` is a HEAD, `read` is a ranged GET — and nothing in the
recorder, the worker, the service or the routes changes.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Frame:
    """One camera frame exactly as it arrived: JPEG bytes and the server's receive time."""

    received_at: datetime
    jpeg: bytes

    @property
    def size(self) -> int:
        return len(self.jpeg)


@dataclass(frozen=True, slots=True)
class Crop:
    """A rectangle of the frame, in whole even pixels (H.264 4:2:0 needs even sizes)."""

    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class EncodedClip:
    """What the encoder produced: the real span the video covers, and how it was sampled."""

    started_at: datetime
    ended_at: datetime
    duration_seconds: float
    frames: int
    fps: int


class ClipError(Exception):
    """A clip could not be made or found. The message is shown to the instructor, so it says
    what went wrong in words and never carries a student's data."""


class EncoderUnavailableError(ClipError):
    """No usable ffmpeg. Every clip fails with this reason until it is installed."""


class ClipEncodingError(ClipError):
    """ffmpeg ran and failed, or produced nothing usable."""


class ClipMissingError(ClipError):
    """The key names no stored file (purged, or never written)."""


class FrameBuffer(Protocol):
    """A rolling window of recent frames from one camera. Nothing in it is ever persisted."""

    def append(self, frame: Frame) -> None: ...

    def covering(self, start: datetime) -> list[Frame]:
        """What the camera showed from `start` on, oldest first: the last frame received at or
        before `start` (the picture on screen at that instant), then every later frame."""
        ...

    def latest(self) -> Frame | None: ...

    def clear(self) -> None: ...


class ClipEncoder(Protocol):
    def encode(
        self,
        frames: Sequence[Frame],
        *,
        start: datetime,
        end: datetime,
        fps: int,
        crop: Crop | None,
        destination: Path,
    ) -> EncodedClip:
        """Write an H.264 MP4 of `frames` between `start` and `end` to `destination`.

        Blocking and CPU-heavy: callers run it in a worker thread, never on the event loop.
        Raises `ClipError` (or a subclass) with a reason a person can read.
        """
        ...


class ClipStorage(Protocol):
    def new_key(self) -> str:
        """A fresh, non-guessable key for one file."""
        ...

    def save(self, key: str, source: Path) -> int:
        """Take ownership of the finished file at `source`; return its size in bytes."""
        ...

    def size(self, key: str) -> int:
        """Bytes stored under `key`. Raises `ClipMissingError`."""
        ...

    def read(self, key: str, start: int, end: int) -> Iterator[bytes]:
        """Bytes `start`..`end` inclusive, in chunks. Raises `ClipMissingError`."""
        ...

    def delete(self, key: str) -> None:
        """Remove the file. Deleting what is already gone is not an error."""
        ...
