"""Naming the vectors a pipeline variant produces.

`face_embeddings.model_version` names the embedding space a stored vector lives in, and the
backend only ever compares vectors of the same version. A variant that changes how a vector is
computed (flip averaging, a different crop) is a different space even with the same weights, so
it gets its own version: a SHA-256 of the base version and a fixed tag. Still 64 hex characters,
so it fits the column with no migration, and it is deterministic, so two workers agree.
"""

from __future__ import annotations

import hashlib


def derived_version(base_version: str, tag: str) -> str:
    """A new 64-character model_version for a pipeline variant of `base_version`."""
    return hashlib.sha256(f"{base_version}|{tag}".encode()).hexdigest()
