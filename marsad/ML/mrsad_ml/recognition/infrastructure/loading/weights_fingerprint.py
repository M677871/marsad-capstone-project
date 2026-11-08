"""A weights file's SHA-256: the `model_version` stored with every vector the model produces."""

from __future__ import annotations

import hashlib
from pathlib import Path

#: Read in 1 MiB pieces: a 100 MB checkpoint is hashed without holding it in memory.
HASH_CHUNK_BYTES = 1024 * 1024


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(HASH_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()
