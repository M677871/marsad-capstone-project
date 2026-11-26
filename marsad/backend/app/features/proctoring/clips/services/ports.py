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
    """A clip could not be made or found."""


class EncoderUnavailableError(ClipError):
    """No usable ffmpeg."""


class ClipEncodingError(ClipError):
    """ffmpeg ran and failed, or produced nothing usable."""


class ClipMissingError(ClipError):
    """The key names no stored file (purged, or never written)."""


class FrameBuffer(Protocol):
    """A rolling window of recent frames from one camera."""

    def append(self, frame: Frame) -> None: ...

    def covering(self, start: datetime) -> list[Frame]: ...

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
        """Write an H.264 MP4 of `frames` between `start` and `end` to `destination`."""
        ...


class ClipStorage(Protocol):
    def new_key(self) -> str:
        """A fresh, non-guessable key for one file."""
        ...

    def save(self, key: str, source: Path) -> int:
        """Take ownership of the finished file at `source`; return its size in bytes."""
        ...

    def size(self, key: str) -> int:
        """Bytes stored under `key`."""
        ...

    def read(self, key: str, start: int, end: int) -> Iterator[bytes]:
        """Bytes `start`..`end` inclusive, in chunks."""
        ...

    def delete(self, key: str) -> None:
        """Remove the file."""
        ...
