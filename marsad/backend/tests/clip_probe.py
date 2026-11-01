"""Read an MP4 the way a player would, independently of the code that wrote it.

Used by the evidence-clip tests: the file's own stream description (codec, pixel format, size,
frame rate, duration), a checksum of every decoded frame (which proves each one decodes, and
counts them), and the order of the top-level MP4 boxes (faststart puts `moov` before `mdat`).
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.features.proctoring.clips.services.ffmpeg_encoder import find_ffmpeg

FFMPEG = find_ffmpeg()


@dataclass(frozen=True)
class Probe:
    codec: str
    pixel_format: str
    width: int
    height: int
    fps: float
    duration: float
    frames: int
    faststart: bool


def probe(path: Path) -> Probe:
    described = subprocess.run(
        [str(FFMPEG), "-hide_banner", "-i", str(path)], capture_output=True, check=False
    ).stderr.decode(errors="replace")
    stream = re.search(
        r"Video: (\w+).*?, (\w+)(?:\([^)]*\))?, (\d+)x(\d+).*?, ([\d.]+) fps", described
    )
    duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", described)
    assert stream, described
    assert duration, described
    hours, minutes, seconds = duration.groups()

    checksums = subprocess.run(
        [str(FFMPEG), "-hide_banner", "-v", "error", "-i", str(path), "-f", "framemd5", "-"],
        capture_output=True,
        check=True,
    ).stdout.decode()
    frames = sum(1 for line in checksums.splitlines() if line and not line.startswith("#"))

    return Probe(
        codec=stream.group(1),
        pixel_format=stream.group(2),
        width=int(stream.group(3)),
        height=int(stream.group(4)),
        fps=float(stream.group(5)),
        duration=int(hours) * 3600 + int(minutes) * 60 + float(seconds),
        frames=frames,
        faststart=moov_before_mdat(path.read_bytes()),
    )


def moov_before_mdat(data: bytes) -> bool:
    """Walk the top-level boxes: faststart puts the index (moov) before the media (mdat)."""
    order: list[bytes] = []
    position = 0
    while position + 8 <= len(data):
        size = int.from_bytes(data[position : position + 4], "big")
        kind = data[position + 4 : position + 8]
        if size == 1:  # a 64-bit size follows
            size = int.from_bytes(data[position + 8 : position + 16], "big")
        order.append(kind)
        if size < 8:
            break
        position += size
    return b"moov" in order and b"mdat" in order and order.index(b"moov") < order.index(b"mdat")
