from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AgreementConfig:
    """Two-photo agreement (rules/photo_agreement.py; docs/ml.md)."""

    enabled: bool = True
