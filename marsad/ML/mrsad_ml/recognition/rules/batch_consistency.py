from __future__ import annotations

from collections.abc import Iterable


def consistency(similarities: Iterable[float]) -> float:
    """The weakest pairwise similarity in an enrolment batch."""
    values = list(similarities)
    return min(values) if values else 1.0
