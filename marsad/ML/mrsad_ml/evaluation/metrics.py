"""Recognition metrics, computed with the platform's own decision code.

Three views of the same vectors, from the most abstract to the closest to a classroom:

* **verification**: every genuine pair (same person) against every impostor pair (different
  people). TAR at FAR 0.1% and 1%, the EER, and what the platform's two thresholds mean on this
  data. Comparable in kind to ML_EVALUATION.md, but over all pairs of a fixed subset rather than
  LFW's 6 000 listed pairs, so far more impostor pairs back the FAR = 0.1% point.
* **identification**: simulated rosters. Each roster student is enrolled from their first photos
  that show exactly one face (spec §4.3) and must pass the platform's batch-consistency rule;
  their other photos are queries, and so are faces of people *not* on the roster. Every query is
  scored the way `best_per_student` does it (a student's best photo, top-2 kept) and decided by
  `mrsad_ml`'s `decide` with the platform's thresholds and margin.
* **sessions**: K-of-T. A student sits in front of the camera at 5 frames a second; each frame is
  one of their query photos; the platform's `AttendanceTracker` decides when they are marked.

LFW is press photography of adults, so these numbers describe the pipeline on hard still photos,
not a prediction of a classroom (ML_EVALUATION.md, "What LFW does and does not tell us").
"""

from __future__ import annotations

import math
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import numpy as np

from mrsad_ml.config import Combine
from mrsad_ml.matching.confirmation import AttendanceTracker
from mrsad_ml.matching.decision import Candidate, MatchDecision, Thresholds, decide
from mrsad_ml.matching.scoring import student_score


# --------------------------------------------------------------------------------------------
# Verification
# --------------------------------------------------------------------------------------------
def _pair_scores(
    vectors: np.ndarray, mask: np.ndarray, identities: Sequence[str], enrollable: Sequence[bool]
) -> tuple[np.ndarray, np.ndarray]:
    index = np.flatnonzero(mask)
    names = np.asarray(identities)[index]
    people = np.asarray(enrollable)[index]
    matrix = vectors[index] @ vectors[index].T
    upper = np.triu_indices(len(index), k=1)
    scores = matrix[upper]
    same = names[upper[0]] == names[upper[1]]
    # Genuine pairs come from the people (strangers have one photo each, so none of their own).
    genuine = scores[same & people[upper[0]]]
    impostor = scores[~same]
    return genuine.astype(np.float64), impostor.astype(np.float64)


def _tar_at_far(genuine: np.ndarray, impostor_sorted: np.ndarray, far: float) -> tuple[float, float]:
    """The lowest threshold whose false-accept rate is at most `far`, and the TAR there."""
    allowed = math.floor(far * impostor_sorted.size)
    # Scores strictly above the threshold are accepts; pick it so `allowed` impostors exceed it.
    threshold = float(impostor_sorted[-allowed - 1]) if allowed < impostor_sorted.size else -1.0
    return float(np.mean(genuine > threshold)), threshold


def _eer(genuine: np.ndarray, impostor: np.ndarray) -> tuple[float, float]:
    low, high = -1.0, 1.0
    for _ in range(60):
        middle = (low + high) / 2
        far = float(np.mean(impostor >= middle))
        frr = float(np.mean(genuine < middle))
        if far > frr:
            low = middle
        else:
            high = middle
    threshold = (low + high) / 2
    return (float(np.mean(impostor >= threshold)) + float(np.mean(genuine < threshold))) / 2, threshold


def verification(
    vectors: np.ndarray,
    mask: np.ndarray,
    identities: Sequence[str],
    enrollable: Sequence[bool],
    *,
    accept: float,
    review: float,
) -> dict[str, float | int]:
    genuine, impostor = _pair_scores(vectors, mask, identities, enrollable)
    ordered = np.sort(impostor)
    tar_01, t_01 = _tar_at_far(genuine, ordered, 0.001)
    tar_1, t_1 = _tar_at_far(genuine, ordered, 0.01)
    tar_001, t_001 = _tar_at_far(genuine, ordered, 0.0001)
    eer, t_eer = _eer(genuine, impostor)
    return {
        "genuine_pairs": int(genuine.size),
        "impostor_pairs": int(impostor.size),
        "tar_at_far_0_01pct": tar_001,
        "threshold_at_far_0_01pct": t_001,
        "tar_at_far_0_1pct": tar_01,
        "threshold_at_far_0_1pct": t_01,
        "tar_at_far_1pct": tar_1,
        "threshold_at_far_1pct": t_1,
        "eer": eer,
        "eer_threshold": t_eer,
        "genuine_mean": float(genuine.mean()),
        "impostor_mean": float(impostor.mean()),
        # What the platform's own thresholds mean on this data.
        "tar_at_accept": float(np.mean(genuine >= accept)),
        "far_at_accept": float(np.mean(impostor >= accept)),
        "tar_at_review": float(np.mean(genuine >= review)),
        "far_at_review": float(np.mean(impostor >= review)),
    }


# --------------------------------------------------------------------------------------------
# Roster identification
# --------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Enrolled:
    name: str
    student_id: uuid.UUID
    enrollment: tuple[int, ...]
    queries: tuple[int, ...]


@dataclass
class Gallery:
    """Who could be enrolled, and why the others could not."""

    enrolled: list[Enrolled]
    too_few_single_face_photos: int
    refused_inconsistent: int
    no_query_left: int
    skipped_photos_not_single: int
    weakest_pairs: list[float]


def _weakest_pair(rows: np.ndarray) -> float:
    weakest = 1.0
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            weakest = min(weakest, float(rows[i] @ rows[j]))
    return weakest


def build_gallery(
    vectors: np.ndarray,
    mask: np.ndarray,
    identities: Sequence[str],
    enrollable: Sequence[bool],
    single_face: Sequence[bool],
    *,
    photos: int,
    consistency: float,
) -> Gallery:
    """Enroll every person the platform would accept, the way the platform would."""
    by_name: dict[str, list[int]] = {}
    for index, (name, person) in enumerate(zip(identities, enrollable, strict=True)):
        if person:
            by_name.setdefault(name, []).append(index)

    gallery = Gallery([], 0, 0, 0, 0, [])
    for name, indices in by_name.items():
        usable = [i for i in indices if mask[i]]
        enrollment = [i for i in usable if single_face[i]][:photos]
        gallery.skipped_photos_not_single += sum(
            1 for i in usable[: usable.index(enrollment[-1]) + 1 if enrollment else 0] if not single_face[i]
        )
        if len(enrollment) < photos:
            gallery.too_few_single_face_photos += 1
            continue
        weakest = _weakest_pair(vectors[enrollment])
        gallery.weakest_pairs.append(weakest)
        if weakest < consistency:
            gallery.refused_inconsistent += 1
            continue
        queries = tuple(i for i in usable if i not in enrollment)
        if not queries:
            gallery.no_query_left += 1
            continue
        gallery.enrolled.append(
            Enrolled(name, uuid.uuid5(uuid.NAMESPACE_URL, f"lfw:{name}"), tuple(enrollment), queries)
        )
    return gallery


def _candidates(
    query: np.ndarray, roster: Sequence[Enrolled], vectors: np.ndarray, limit: int, combine: Combine = "max"
) -> list[Candidate]:
    """`best_per_student`: each student's score (matching/scoring.py), nearest first, `limit` kept."""
    scored = [
        Candidate(student.student_id, student_score(vectors[list(student.enrollment)], query, combine))
        for student in roster
    ]
    scored.sort(key=lambda candidate: candidate.similarity, reverse=True)
    return scored[:limit]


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
                candidates = _candidates(vectors[query], roster, vectors, limit, combine)
                tally.genuine_queries += 1
                tally.rank1_correct += int(candidates[0].student_id == student.student_id)
                tally.genuine[_classify_genuine(decide(candidates, thresholds), student.student_id)] += 1
        for query in unknown:
            decision = decide(_candidates(vectors[query], roster, vectors, limit, combine), thresholds)
            tally.unknown[decision.outcome] += 1
    return tally, used


# --------------------------------------------------------------------------------------------
# K-of-T sessions
# --------------------------------------------------------------------------------------------
def sessions(
    vectors: np.ndarray,
    mask: np.ndarray,
    rosters: Sequence[tuple[list[Enrolled], list[int]]],
    identities: Sequence[str],
    thresholds: Thresholds,
    *,
    confirm_k: int,
    window_seconds: float,
    fps: float = 5.0,
    seconds: float = 60.0,
    limit: int = 2,
    seed: int = 2026,
    combine: Combine = "max",
) -> dict[str, object]:
    """Each roster student, then one outsider per roster, in front of the camera for `seconds`.

    Every frame is one of the person's own photos, drawn at random, decided by `decide` and fed
    to the platform's `AttendanceTracker`. Records how long marking takes, how often the wrong
    student is marked, and how often an outsider gets marked as somebody.
    """
    rng = np.random.default_rng(seed)
    start = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
    frames = int(seconds * fps)
    marked_times: list[float] = []
    never_marked = wrong_marked = students = 0
    outsider_runs = outsider_marked = 0
    decisions: dict[tuple[int, int], MatchDecision] = {}
    photos_of: dict[str, list[int]] = {}
    for index, name in enumerate(identities):
        if mask[index]:
            photos_of.setdefault(name, []).append(index)

    def decided(roster_index: int, roster: list[Enrolled], query: int) -> MatchDecision:
        key = (roster_index, query)
        if key not in decisions:
            decisions[key] = decide(_candidates(vectors[query], roster, vectors, limit, combine), thresholds)
        return decisions[key]

    for roster_index, (roster, unknown) in enumerate(rosters):
        for student in roster:
            students += 1
            tracker = AttendanceTracker(thresholds, confirm_k=confirm_k, window_seconds=window_seconds)
            outcome = None
            for frame in range(frames):
                query = int(rng.choice(student.queries))
                sighting = tracker.observe_decision(
                    decided(roster_index, roster, query), now=start + timedelta(seconds=frame / fps)
                )
                if sighting.outcome == "marked":
                    outcome = (frame / fps, sighting.student_id)
                    break
            if outcome is None:
                never_marked += 1
            elif outcome[1] != student.student_id:
                wrong_marked += 1
            else:
                marked_times.append(outcome[0])

        # One outsider per roster: a stranger (one photo), or an off-roster person (all of theirs).
        photos = photos_of[identities[unknown[0]]]
        tracker = AttendanceTracker(thresholds, confirm_k=confirm_k, window_seconds=window_seconds)
        outsider_runs += 1
        for frame in range(frames):
            query = int(rng.choice(photos))
            sighting = tracker.observe_decision(
                decided(roster_index, roster, query), now=start + timedelta(seconds=frame / fps)
            )
            if sighting.outcome == "marked":
                outsider_marked += 1
                break

    times = np.asarray(marked_times) if marked_times else np.asarray([np.nan])
    return {
        "students": students,
        "marked_correctly": len(marked_times),
        "marked_as_someone_else": wrong_marked,
        "not_marked_in_60s": never_marked,
        "seconds_to_mark_median": float(np.nanmedian(times)),
        "seconds_to_mark_p95": float(np.nanpercentile(times, 95)),
        "outsider_sessions": outsider_runs,
        "outsiders_marked_as_a_student": outsider_marked,
    }
