"""Simulated class rosters, every face decided with the platform's own rule.

For one split: the people the platform would enroll (three single-face photos whose every pair
agrees at >= ENROLL_CONSISTENCY: `mrsad_ml.evaluation.metrics.build_gallery`), random rosters of
them, and for each roster its **genuine** queries (each roster student's other photos) and its
**unknown** queries (strangers, and one photo of enrolled people who are not on this roster).

Scoring is vectorised: one face against every roster student's enrollment photos at once
(float64), combined per student the way `MATCH_COMBINE` says. Then the face's best
`DECISION_CANDIDATES` students go through `mrsad_ml.decide`, exactly as the backend passes the
top of its pgvector search, and through any extra rule the policy names (the same functions the
backend calls). `check_against_reference` pins the vectorised scores to `mrsad_ml.student_score`.

Outcome codes:

* genuine: reject, review_correct, review_wrong, accept_correct, accept_wrong, no_face
* unknown: reject, review, accept, no_face

`no_face` only occurs under a query condition (the transformed photo lost its face).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np

from mrsad_ml import (
    DECISION_CANDIDATES,
    Candidate,
    MatchDecision,
    Thresholds,
    decide,
    student_score,
)
from mrsad_ml.evaluation import metrics

GENUINE = ("reject", "review_correct", "review_wrong", "accept_correct", "accept_wrong", "no_face")
UNKNOWN = ("reject", "review", "accept", "no_face")
G = {name: code for code, name in enumerate(GENUINE)}
U = {name: code for code, name in enumerate(UNKNOWN)}

#: A rule applied after `decide`: (decision, every roster student's score for this face, the
#: students' ids in score order, the per-photo scores (students x photos)) -> decision.
Gate = Callable[[MatchDecision, np.ndarray, Sequence[uuid.UUID], np.ndarray], MatchDecision]


@dataclass(frozen=True)
class Policy:
    """One way of deciding: how photos combine, the three thresholds, and extra rules in order."""

    name: str
    combine: str = "max"
    accept: float = 0.47
    review: float = 0.39
    margin: float = 0.05
    gates: tuple[Gate, ...] = ()
    #: Free text for the results file: what this policy is.
    note: str = ""
    #: A query-side step on the live frame before detection (harness/preps.py), or None. Measured
    #: on the condition sets, where "clean" is the reference; enrollment is never prepared.
    prep: str | None = None
    #: A live-face filter on the quality measurements (conditions.QUALITY_FIELDS order): a face it
    #: refuses is not matched at all, as if it had not been seen. Condition sets only.
    keep_face: Callable[[np.ndarray], bool] | None = None
    #: The live detector keeps faces down to this box side (pixels) instead of the detector's own
    #: minimum (40); the network and its image pyramid are unchanged. Condition sets only.
    live_min_face: float | None = None

    @property
    def thresholds(self) -> Thresholds:
        return Thresholds(accept=self.accept, review=self.review, margin=self.margin)


@dataclass
class RosterSet:
    split: str
    size: int
    students: list[metrics.Enrolled]
    #: Per roster: positions into `students`.
    rosters: list[np.ndarray]
    #: Per roster: image indices of the unknown faces shown to it.
    unknown: list[np.ndarray]
    identities: Sequence[str] = field(repr=False, default=())


def make_rosters(
    students: list[metrics.Enrolled],
    strangers: Sequence[int],
    identities: Sequence[str],
    *,
    split: str,
    size: int,
    count: int,
    unknown_per_roster: int,
    seed: int,
) -> RosterSet:
    rng = np.random.default_rng(seed)
    size = min(size, len(students))
    rosters: list[np.ndarray] = []
    unknown: list[np.ndarray] = []
    for _ in range(count):
        picks = np.sort(rng.choice(len(students), size=size, replace=False))
        on = set(picks.tolist())
        outsiders = list(strangers) + [
            student.queries[0] for position, student in enumerate(students) if position not in on
        ]
        chosen = rng.choice(len(outsiders), size=min(unknown_per_roster, len(outsiders)), replace=False)
        rosters.append(picks)
        unknown.append(np.asarray([outsiders[i] for i in chosen], dtype=np.int64))
    return RosterSet(split, size, students, rosters, unknown, identities)


def enrollment_block(vectors: np.ndarray, students: Sequence[metrics.Enrolled]) -> np.ndarray:
    """(n students, photos, 512) float64: each student's enrollment vectors."""
    return np.stack([vectors[list(student.enrollment)] for student in students]).astype(np.float64)


def scores_for(combine: str, enrollment: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(faces x students) combined scores, and (faces x students x photos) per-photo scores."""
    photo = np.einsum("md,npd->mnp", faces.astype(np.float64), enrollment)
    if combine == "max":
        return photo.max(axis=2), photo
    if combine == "mean":
        return photo.mean(axis=2), photo
    if combine == "centroid":
        centroid = enrollment.mean(axis=1)
        centroid /= np.linalg.norm(centroid, axis=1, keepdims=True)
        return faces.astype(np.float64) @ centroid.T, photo
    # Exploration only (not platform rules): the median photo, and the mean of the best two.
    if combine == "median":
        return np.median(photo, axis=2), photo
    if combine == "top2mean":
        return np.sort(photo, axis=2)[:, :, -2:].mean(axis=2), photo
    raise ValueError(f"unknown combine {combine!r}")


def decide_faces(
    policy: Policy, enrollment: np.ndarray, student_ids: Sequence[uuid.UUID], faces: np.ndarray
) -> tuple[list[MatchDecision], np.ndarray]:
    """Every face's decision against one roster; also returns each face's best student position."""
    scores, photo = scores_for(policy.combine, enrollment, faces)
    order = np.argsort(-scores, axis=1, kind="stable")
    thresholds = policy.thresholds
    decisions: list[MatchDecision] = []
    for row in range(scores.shape[0]):
        top = order[row, :DECISION_CANDIDATES]
        decision = decide([Candidate(student_ids[i], float(scores[row, i])) for i in top], thresholds)
        if policy.gates:
            ranked_ids = [student_ids[i] for i in order[row]]
            ranked_scores = scores[row, order[row]]
            ranked_photo = photo[row, order[row]]
            for gate in policy.gates:
                decision = gate(decision, ranked_scores, ranked_ids, ranked_photo)
        decisions.append(decision)
    return decisions, order[:, 0]


@dataclass
class Decided:
    """Every query of a roster set under one policy, one row per (roster, query)."""

    kind: np.ndarray  # 0 genuine, 1 unknown
    cluster: list[str]  # whose face the query is
    outcome: np.ndarray
    similarity: np.ndarray
    rank1: np.ndarray  # genuine: the best-scoring student is the right one
    roster: np.ndarray
    image: np.ndarray
    #: (roster, image) -> the decision, for the K-of-T sessions.
    decisions: dict[tuple[int, int], MatchDecision] = field(repr=False, default_factory=dict)

    def mask(self, kind: str) -> np.ndarray:
        return self.kind == (0 if kind == "genuine" else 1)


def decide_rosters(
    policy: Policy,
    rosters: RosterSet,
    enrollment_vectors: np.ndarray,
    query_vectors: np.ndarray,
    query_found: np.ndarray,
    *,
    genuine_filter: Callable[[metrics.Enrolled], Sequence[int]] | None = None,
    keep_decisions: bool = False,
) -> Decided:
    """Decide every query of every roster. `query_vectors`/`query_found` are indexed by image
    (the clean cache, or a condition's vectors placed at their images); `genuine_filter` picks
    which of a student's query photos are asked (default: all of them)."""
    kinds: list[int] = []
    clusters: list[str] = []
    outcomes: list[int] = []
    sims: list[float] = []
    rank1: list[bool] = []
    roster_ids: list[int] = []
    images: list[int] = []
    kept: dict[tuple[int, int], MatchDecision] = {}
    identities = rosters.identities
    for r, (picks, unknown) in enumerate(zip(rosters.rosters, rosters.unknown, strict=True)):
        students = [rosters.students[p] for p in picks]
        ids = [student.student_id for student in students]
        block = enrollment_block(enrollment_vectors, students)
        genuine: list[tuple[int, int]] = []  # (image, roster position)
        for position, student in enumerate(students):
            for image in genuine_filter(student) if genuine_filter else student.queries:
                genuine.append((int(image), position))
        asked = [image for image, _ in genuine] + [int(image) for image in unknown]
        usable = [image for image in asked if query_found[image]]
        decided: dict[int, tuple[MatchDecision, int]] = {}
        if usable:
            faces = query_vectors[usable]
            decisions, best = decide_faces(policy, block, ids, faces)
            decided = {image: (d, int(b)) for image, d, b in zip(usable, decisions, best, strict=True)}
        for image, position in genuine:
            kinds.append(0)
            clusters.append(students[position].name)
            roster_ids.append(r)
            images.append(image)
            if image not in decided:
                outcomes.append(G["no_face"])
                sims.append(np.nan)
                rank1.append(False)
                continue
            decision, best = decided[image]
            if keep_decisions:
                kept[(r, image)] = decision
            rank1.append(best == position)
            sims.append(decision.similarity)
            if decision.outcome == "reject":
                outcomes.append(G["reject"])
            else:
                correct = decision.student_id == ids[position]
                outcomes.append(G[f"{decision.outcome}_{'correct' if correct else 'wrong'}"])
        for image in unknown:
            image = int(image)
            kinds.append(1)
            clusters.append(identities[image])
            roster_ids.append(r)
            images.append(image)
            rank1.append(False)
            if image not in decided:
                outcomes.append(U["no_face"])
                sims.append(np.nan)
                continue
            decision, _ = decided[image]
            if keep_decisions:
                kept[(r, image)] = decision
            sims.append(decision.similarity)
            outcomes.append(U[decision.outcome])
    return Decided(
        kind=np.asarray(kinds, dtype=np.int8),
        cluster=clusters,
        outcome=np.asarray(outcomes, dtype=np.int8),
        similarity=np.asarray(sims, dtype=np.float64),
        rank1=np.asarray(rank1, dtype=bool),
        roster=np.asarray(roster_ids, dtype=np.int32),
        image=np.asarray(images, dtype=np.int64),
        decisions=kept,
    )


def check_against_reference(
    rosters: RosterSet, vectors: np.ndarray, *, combine: str, sample: int = 20
) -> dict[str, float | int]:
    """The vectorised scores against `mrsad_ml.student_score` (the numpy twin of the pgvector
    query) on the first `sample` rosters' first query per student."""
    worst = 0.0
    checked = 0
    for picks in rosters.rosters[:sample]:
        students = [rosters.students[p] for p in picks]
        block = enrollment_block(vectors, students)
        faces = np.stack([vectors[s.queries[0]] for s in students])
        scores, _ = scores_for(combine, block, faces)
        for row, _student in enumerate(students):
            for column, other in enumerate(students):
                reference = student_score(vectors[list(other.enrollment)], faces[row], combine)  # type: ignore[arg-type]
                worst = max(worst, abs(reference - float(scores[row, column])))
                checked += 1
    return {"scores_checked": checked, "largest_difference": worst}
