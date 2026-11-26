from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AutoMarkConfig:
    """The auto-mark level (rules/auto_mark_level.py; docs/ml.md)."""

    level: float | None = 0.70
