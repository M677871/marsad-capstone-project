from __future__ import annotations

import hashlib
from collections.abc import Sequence

SPLITS = ("dev", "test")
_SALT = "mrsad-eval-split-v1"


def split_of(identity: str) -> str:
    """'dev' or 'test' for this person."""
    digest = hashlib.sha256(f"{_SALT}:{identity}".encode()).digest()
    return SPLITS[digest[0] & 1]


def members(identities: Sequence[str], split: str) -> list[int]:
    """Indices of the images whose person is on `split`."""
    if split not in SPLITS:
        raise ValueError(f"unknown split {split!r}; one of {SPLITS}")
    return [index for index, name in enumerate(identities) if split_of(name) == split]
