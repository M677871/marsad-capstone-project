"""Evidence clips on the local filesystem: `ClipStorage` for one machine.

Files live under `CLIP_STORAGE_DIR` (default `marsad/backend/var/clips`, git-ignored) as
`<2 hex>/<32 hex>.mp4`. The key is 128 random bits from `secrets`: it says nothing about the
exam, the student or the time, and cannot be guessed — though nothing is served by key alone
anyway; every byte goes through the authenticated stream endpoint.

A key that is not exactly that shape is refused before it touches the filesystem, so a stored
key can never become a path outside the folder.

Moving to S3 or MinIO is a second `ClipStorage` with the same five methods (ports.py).
"""

from __future__ import annotations

import contextlib
import os
import re
import secrets
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from app.features.proctoring.clips.services.ports import ClipMissingError

KEY_PATTERN = re.compile(r"^[0-9a-f]{2}/[0-9a-f]{32}\.mp4$")
CHUNK_BYTES = 64 * 1024


class LocalClipStorage:
    def __init__(self, root: Path) -> None:
        self.root = root

    def new_key(self) -> str:
        token = secrets.token_hex(16)
        return f"{token[:2]}/{token}.mp4"

    def _path(self, key: str) -> Path:
        if not KEY_PATTERN.fullmatch(key):
            raise ClipMissingError("That clip reference is not valid.")
        return self.root / key

    def save(self, key: str, source: Path) -> int:
        target = self._path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(source, target)  # same filesystem: atomic, never a half-written clip
        except OSError:
            shutil.move(str(source), str(target))
        return target.stat().st_size

    def size(self, key: str) -> int:
        try:
            return self._path(key).stat().st_size
        except FileNotFoundError as exc:
            raise ClipMissingError("The clip's file is no longer stored.") from exc

    def read(self, key: str, start: int, end: int) -> Iterator[bytes]:
        path = self._path(key)
        try:
            handle = path.open("rb")
        except FileNotFoundError as exc:
            raise ClipMissingError("The clip's file is no longer stored.") from exc
        return _chunks(handle, start, end)

    def delete(self, key: str) -> None:
        path = self._path(key)
        path.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            path.parent.rmdir()  # only succeeds when the shard folder is now empty


def _chunks(handle: BinaryIO, start: int, end: int) -> Iterator[bytes]:
    with handle:
        handle.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = handle.read(min(CHUNK_BYTES, remaining))
            if not chunk:
                return
            remaining -= len(chunk)
            yield chunk
