"""The identity decision: turning similarity scores into accept / review / reject (D-ML-2).

This module holds **only the decision**, not the search. The candidate scores come from a
pgvector query in the backend (`app/features/enrollment/repositories/embedding_repository.py`),
because all database access in Mrsad goes through SQLAlchemy — see the root CLAUDE.md, "ORM-only
database access". Keeping the rule here means it is unit-testable with no database and no model,
and it is the one place the thresholds are applied.

Two thresholds plus a runner-up margin, per plan §10:

* `>= accept` **and** clearly ahead of the runner-up  -> marked automatically, `marked_by=ai`
* `>= review`                                         -> offered to the instructor as a
                                                         suggestion, never marked on its own
* below that                                          -> nothing at all

The margin matters because a classroom roster contains siblings, twins and lookalikes: a score
that is high for two students at once is not evidence for either.
"""

from __future__ import annotations

from collections.abc import Iterable

from mrsad_ml.recognition.domain.candidate import Candidate
from mrsad_ml.recognition.domain.match_decision import MatchDecision
from mrsad_ml.recognition.domain.thresholds import Thresholds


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
