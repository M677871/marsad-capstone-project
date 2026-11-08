"""Every face against one roster, summarised by the numbers the platform's decision reads.

The platform decides a face from four numbers (backend `process_frame`): the best student's score
`s1` (`max` over their photos, the pgvector search), the runner-up's `s2` (the margin), and, with
MATCH_TWO_PHOTO_AGREEMENT, the mean of the best student's two best photos (`agree`). Computing them
once per (roster, face) lets a threshold sweep decide hundreds of thousands of faces at every
setting in a few array operations instead of re-scoring.

`decide_arrays` is the vectorised twin of `mrsad_ml.decide` followed by
`mrsad_ml.require_agreement` (and, when given, an auto-mark level). `check_against_platform` pins
it to those functions on every face of a roster set, so the sweep is the platform's rule, not a
re-implementation that drifted.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from harness.rosters import RosterSet, enrollment_block, scores_for
from mrsad_ml import DECISION_CANDIDATES, Candidate, Thresholds, decide, require_agreement, two_best_mean


@dataclass
class FaceScores:
    """One row per (roster, face) shown to it; faces with no detection are left out."""

    kind: np.ndarray  # 0 genuine (a roster student's own photo), 1 unknown (nobody on the roster)
    cluster: list[str]  # whose face it is (the bootstrap resamples whole people)
    roster: np.ndarray
    image: np.ndarray
    s1: np.ndarray  # best student's score
    s2: np.ndarray  # runner-up's score
    agree: np.ndarray  # mean of the best student's two best photo scores
    best: np.ndarray  # position of the best student in the roster
    correct: np.ndarray  # genuine: the best student is the right one (False for unknown)
    #: the student ids of each roster, for the reference check
    ids: list[list[uuid.UUID]]

    def mask(self, kind: str) -> np.ndarray:
        return self.kind == (0 if kind == "genuine" else 1)


def face_scores(
    rosters: RosterSet,
    enrollment_vectors: np.ndarray,
    query_vectors: np.ndarray,
    query_found: np.ndarray,
    *,
    unknown: Sequence[np.ndarray] | None = None,
) -> FaceScores:
    """Score every roster's genuine queries (its students' other photos) and unknown faces
    (`rosters.unknown`, or `unknown` per roster) with `max`, as the platform does."""
    kind: list[int] = []
    cluster: list[str] = []
    roster_ids: list[int] = []
    images: list[int] = []
    s1: list[np.ndarray] = []
    s2: list[np.ndarray] = []
    agree: list[np.ndarray] = []
    best: list[np.ndarray] = []
    correct: list[np.ndarray] = []
    ids_out: list[list[uuid.UUID]] = []
    for r, picks in enumerate(rosters.rosters):
        students = [rosters.students[p] for p in picks]
        ids_out.append([s.student_id for s in students])
        block = enrollment_block(enrollment_vectors, students)
        genuine = [(int(q), pos) for pos, s in enumerate(students) for q in s.queries if query_found[int(q)]]
        outsiders = unknown[r] if unknown is not None else rosters.unknown[r]
        strangers = [int(i) for i in outsiders if query_found[int(i)]]
        asked = [image for image, _ in genuine] + strangers
        if not asked:
            continue
        scores, photo = scores_for("max", block, query_vectors[asked])
        order = np.argsort(-scores, axis=1, kind="stable")
        top, second = order[:, 0], order[:, 1]
        rows = np.arange(len(asked))
        s1.append(scores[rows, top])
        s2.append(scores[rows, second])
        best_photos = np.sort(photo[rows, top], axis=1)
        agree.append(best_photos[:, -2:].sum(axis=1) / min(2, best_photos.shape[1]))
        best.append(top)
        owner = np.asarray([pos for _, pos in genuine] + [-1] * len(strangers))
        correct.append(top == owner)
        kind.extend([0] * len(genuine) + [1] * len(strangers))
        cluster.extend([students[pos].name for _, pos in genuine] + [rosters.identities[i] for i in strangers])
        roster_ids.extend([r] * len(asked))
        images.extend(asked)
    return FaceScores(
        kind=np.asarray(kind, dtype=np.int8),
        cluster=cluster,
        roster=np.asarray(roster_ids, dtype=np.int32),
        image=np.asarray(images, dtype=np.int64),
        s1=np.concatenate(s1),
        s2=np.concatenate(s2),
        agree=np.concatenate(agree),
        best=np.concatenate(best),
        correct=np.concatenate(correct),
        ids=ids_out,
    )


def decide_arrays(
    s1: np.ndarray,
    s2: np.ndarray,
    agree: np.ndarray,
    *,
    accept: float,
    review: float,
    margin: float,
    agreement: bool = True,
    level: float | None = None,
    level_on: str = "s1",
) -> tuple[np.ndarray, np.ndarray]:
    """(accepted, sent to review) for every face, by the platform's rule.

    `decide`: accept when s1 >= accept and s1 - s2 >= margin; otherwise review when s1 >= review.
    `require_agreement`: below review on `agree` -> reject; an accept below accept on `agree` ->
    review. `level` (an auto-mark level, the experiment): an accept whose `level_on` score ("s1"
    or "agree") is below it becomes a review.
    """
    clear = (s1 - s2) >= margin
    accepted = (s1 >= accept) & clear
    reviewed = ~accepted & (s1 >= review)
    if agreement:
        rejected = (accepted | reviewed) & (agree < review)
        demoted = accepted & (agree < accept)
        accepted = accepted & ~rejected & ~demoted
        reviewed = (reviewed | demoted) & ~rejected
    if level is not None:
        score = s1 if level_on == "s1" else agree
        demoted = accepted & (score < level)
        accepted = accepted & ~demoted
        reviewed = reviewed | demoted
    return accepted, reviewed


def check_against_platform(
    rosters: RosterSet,
    enrollment_vectors: np.ndarray,
    query_vectors: np.ndarray,
    query_found: np.ndarray,
    thresholds: Thresholds,
    *,
    roster_limit: int = 40,
) -> dict[str, int]:
    """`decide_arrays` against `decide` + `require_agreement` on every face of the first rosters:
    the number of faces compared and the number whose outcome differs (must be 0)."""
    compared = differ = 0
    for r, picks in enumerate(rosters.rosters[:roster_limit]):
        students = [rosters.students[p] for p in picks]
        ids = [s.student_id for s in students]
        block = enrollment_block(enrollment_vectors, students)
        asked = [int(q) for s in students for q in s.queries if query_found[int(q)]]
        asked += [int(i) for i in rosters.unknown[r] if query_found[int(i)]]
        scores, photo = scores_for("max", block, query_vectors[asked])
        order = np.argsort(-scores, axis=1, kind="stable")
        for row in range(len(asked)):
            top = order[row, :DECISION_CANDIDATES]
            decision = decide([Candidate(ids[i], float(scores[row, i])) for i in top], thresholds)
            decision = require_agreement(decision, two_best_mean(photo[row, order[row, 0]].tolist()), thresholds)
            best_photos = np.sort(photo[row, order[row, 0]])
            acc, rev = decide_arrays(
                np.asarray([scores[row, order[row, 0]]]),
                np.asarray([scores[row, order[row, 1]]]),
                np.asarray([best_photos[-2:].sum() / min(2, best_photos.size)]),
                accept=thresholds.accept,
                review=thresholds.review,
                margin=thresholds.margin,
            )
            vector_outcome = "accept" if acc[0] else "review" if rev[0] else "reject"
            compared += 1
            differ += int(vector_outcome != decision.outcome)
    return {"faces_compared": compared, "outcomes_differing": differ}
