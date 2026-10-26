"""The identity decision: turning similarity scores into accept / review / reject (D-ML-2).

This module holds **only the decision**, not the search. The candidate scores come from a
pgvector query in the backend (`app/features/enrollment/recognition.py`), because all database
access in Mrsad goes through SQLAlchemy — see the root CLAUDE.md, "ORM-only database access".
Keeping the rule here means it is unit-testable with no database and no model, and it is the
one place the thresholds are applied.

Two thresholds plus a runner-up margin, per plan §10:

* `>= accept` **and** clearly ahead of the runner-up  -> marked automatically, `marked_by=ai`
* `>= review`                                         -> offered to the instructor as a
                                                         suggestion, never marked on its own
* below that                                          -> nothing at all

The margin matters because a classroom roster contains siblings, twins and lookalikes: a score
that is high for two students at once is not evidence for either.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

Outcome = Literal["accept", "review", "reject"]


@dataclass(frozen=True)
class Candidate:
    """One student's best similarity across all of their enrolment photos."""

    student_id: uuid.UUID
    similarity: float


@dataclass(frozen=True)
class Thresholds:
    """Calibrated in Phase 5 from the aligned LFW evaluation (docs/ML_EVALUATION.md)."""

    accept: float
    review: float
    margin: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.review <= self.accept <= 1.0:
            raise ValueError("thresholds must satisfy 0 <= review <= accept <= 1")
        if self.margin < 0.0:
            raise ValueError("margin must not be negative")


@dataclass(frozen=True)
class MatchDecision:
    outcome: Outcome
    #: The student the score belongs to. Set for accept and review, None for reject.
    student_id: uuid.UUID | None
    similarity: float
    runner_up: float | None
    #: Set when a score cleared `accept` but the runner-up was too close to separate them.
    ambiguous: bool = False


def decide(candidates: Iterable[Candidate], thresholds: Thresholds) -> MatchDecision:
    """Pick the identity for one detected face.

    `candidates` is the scored roster, best-per-student, in any order.
    """
    ranked = sorted(candidates, key=lambda candidate: candidate.similarity, reverse=True)
    if not ranked:
        return MatchDecision("reject", None, similarity=0.0, runner_up=None)

    best = ranked[0]
    runner_up = ranked[1].similarity if len(ranked) > 1 else None
    clear = runner_up is None or (best.similarity - runner_up) >= thresholds.margin

    if best.similarity >= thresholds.accept and clear:
        return MatchDecision("accept", best.student_id, best.similarity, runner_up)
    if best.similarity >= thresholds.review:
        # Includes a high score that the runner-up sits too close to: a human decides.
        return MatchDecision(
            "review", best.student_id, best.similarity, runner_up, ambiguous=not clear
        )
    return MatchDecision("reject", None, best.similarity, runner_up)


def review_confirmed_twins(
    decision: MatchDecision, *, confirmed_distinct: bool, margin: float
) -> MatchDecision:
    """A confirmed-distinct pair (twins) too close to tell apart goes to a human.

    `confirmed_distinct` says the top two candidates are two students a director confirmed are
    different people although their faces are close. When they are, an accept that leads its
    runner-up by less than `margin` becomes a review: the instructor decides, because the stock
    model cannot reliably separate identical twins. Anything else is returned unchanged, and
    `margin=0` turns the rule off.
    """
    if (
        decision.outcome != "accept"
        or not confirmed_distinct
        or decision.runner_up is None
        or decision.similarity - decision.runner_up >= margin
    ):
        return decision
    return MatchDecision(
        "review", decision.student_id, decision.similarity, decision.runner_up, ambiguous=True
    )


def consistency(similarities: Iterable[float]) -> float:
    """The weakest pairwise similarity in an enrolment batch.

    Enrolment takes several photos of one student; the batch is only accepted if **every** pair
    agrees, so one photo of somebody else cannot slip in behind an average (spec §4.3, plan §9.1).
    """
    values = list(similarities)
    return min(values) if values else 1.0


class ThresholdMatcher:
    """`decide` with its thresholds bound, for callers that hold a matcher rather than settings.

    Implements `protocols.Matcher`.
    """

    def __init__(self, thresholds: Thresholds) -> None:
        self.thresholds = thresholds

    def decide(self, candidates: Iterable[Candidate]) -> MatchDecision:
        return decide(candidates, self.thresholds)
