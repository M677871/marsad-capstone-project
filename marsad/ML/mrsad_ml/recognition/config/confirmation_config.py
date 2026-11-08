"""K-of-T: how many accepts, inside how long a window, mark a student present."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ConfirmationConfig:
    """K-of-T: how many accepts, inside how long a window, before a student is marked present."""

    confirm_k: int = 3
    window_seconds: float = 10.0
