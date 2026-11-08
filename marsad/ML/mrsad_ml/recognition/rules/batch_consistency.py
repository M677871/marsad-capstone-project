"""Enrollment's batch rule: every pair of a student's photos must agree; the weakest one decides."""

from __future__ import annotations

from collections.abc import Iterable


def consistency(similarities: Iterable[float]) -> float:
    """The weakest pairwise similarity in an enrolment batch.

    Enrolment takes several photos of one student; the batch is only accepted if **every** pair
    agrees, so one photo of somebody else cannot slip in behind an average (spec §4.3, plan §9.1).
    """
    values = list(similarities)
    return min(values) if values else 1.0
