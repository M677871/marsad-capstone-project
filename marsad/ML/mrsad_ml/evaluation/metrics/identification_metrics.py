"""Roster identification: random rosters, every query decided as the platform decides, tallied."""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from mrsad_ml.evaluation.metrics.enrollment_gallery import Enrolled, Gallery
from mrsad_ml.evaluation.metrics.roster_candidates import candidates_for
from mrsad_ml.recognition.config.matching_config import Combine
from mrsad_ml.recognition.domain.match_decision import MatchDecision
from mrsad_ml.recognition.domain.thresholds import Thresholds
from mrsad_ml.recognition.rules.match_rule import decide


@dataclass
class Tally:
    genuine: Counter[str]
    unknown: Counter[str]
    rank1_correct: int = 0
    genuine_queries: int = 0

    def as_dict(self) -> dict[str, object]:
        g, u = self.genuine, self.unknown
        g_total, u_total = sum(g.values()), sum(u.values())
        return {
            "genuine_queries": g_total,
            "unknown_queries": u_total,
            "rank1_accuracy": self.rank1_correct / max(1, self.genuine_queries),
            "genuine": dict(sorted(g.items())),
            "unknown": dict(sorted(u.items())),
            # The rates that matter, spelled out.
            "true_accept_rate": g["accept_correct"] / max(1, g_total),
            "wrong_person_accept_rate": g["accept_wrong"] / max(1, g_total),
            "genuine_to_review_rate": (g["review_correct"] + g["review_wrong"]) / max(1, g_total),
            "false_reject_rate": g["reject"] / max(1, g_total),
            "unknown_accept_rate": u["accept"] / max(1, u_total),
            "unknown_review_rate": u["review"] / max(1, u_total),
        }


def _classify_genuine(decision: MatchDecision, truth: uuid.UUID) -> str:
    if decision.outcome == "reject":
        return "reject"
    correct = decision.student_id == truth
    return f"{decision.outcome}_{'correct' if correct else 'wrong'}"


def identification(
    vectors: np.ndarray,
    gallery: Gallery,
    unknown_pool: Sequence[int],
    thresholds: Thresholds,
    *,
    roster_size: int,
    rosters: int,
    unknown_per_roster: int,
    limit: int = 2,
    seed: int = 2026,
    combine: Combine = "max",
) -> tuple[Tally, list[tuple[list[Enrolled], list[int]]]]:
    """Score every query of `rosters` random rosters; return the tally and the rosters used."""
    rng = np.random.default_rng(seed)
    tally = Tally(Counter(), Counter())
    used: list[tuple[list[Enrolled], list[int]]] = []
    everyone = gallery.enrolled
    for _ in range(rosters):
        picks = rng.choice(len(everyone), size=min(roster_size, len(everyone)), replace=False)
        roster = [everyone[i] for i in picks]
        on_roster = {student.name for student in roster}
        # Unknown faces: strangers, and query photos of enrolled people who are not on this roster.
        outsiders = [i for i in unknown_pool] + [
            q for student in everyone if student.name not in on_roster for q in student.queries[:1]
        ]
        size = min(unknown_per_roster, len(outsiders))
        unknown = [int(i) for i in rng.choice(outsiders, size=size, replace=False)]
        used.append((roster, unknown))

        for student in roster:
            for query in student.queries:
                candidates = candidates_for(vectors[query], roster, vectors, limit, combine)
                tally.genuine_queries += 1
                tally.rank1_correct += int(candidates[0].student_id == student.student_id)
                tally.genuine[
                    _classify_genuine(decide(candidates, thresholds), student.student_id)
                ] += 1
        for query in unknown:
            decision = decide(
                candidates_for(vectors[query], roster, vectors, limit, combine), thresholds
            )
            tally.unknown[decision.outcome] += 1
    return tally, used
