from __future__ import annotations

import hashlib


def derived_version(base_version: str, tag: str) -> str:
    """A new 64-character model_version for a pipeline variant of `base_version`."""
    return hashlib.sha256(f"{base_version}|{tag}".encode()).hexdigest()
