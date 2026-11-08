"""DEV and TEST: an identity-disjoint split of the benchmark set.

Every experiment is tuned on DEV and reported on TEST, and TEST is never used to choose anything.
The split is by person, never by photograph: all of a person's photos fall on one side, so a TEST
number never benefits from a face seen while tuning. Strangers are split the same way.

The side is a salted SHA-256 of the identity's name, so it is the same on every machine and does
not depend on the order or size of the set: adding images never moves a person between sides.
"""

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
