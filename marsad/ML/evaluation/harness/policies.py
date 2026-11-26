from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence

import numpy as np

from harness.conditions import QUALITY_FIELDS
from harness.rosters import Gate, Policy
from mrsad_ml import MatchDecision, Thresholds, require_agreement, two_best_mean

BASELINE = Policy(
    "baseline",
    note="the platform at Step 0 (2026-11-02): max, 0.47 / 0.39, margin 0.05, no agreement rule",
)


def explore_roster_z(z_min: float, *, cohort: int | None = None, min_cohort: int = 5) -> Gate:
    """Accept only when the best student stands out from the rest of the roster."""

    def gate(
        decision: MatchDecision,
        scores: np.ndarray,
        _ids: Sequence[uuid.UUID],
        _photo: np.ndarray,
    ) -> MatchDecision:
        if decision.outcome != "accept":
            return decision
        others = scores[1:] if cohort is None else scores[1 : 1 + cohort]
        if others.size < min_cohort:
            return decision
        spread = float(others.std())
        z = (float(scores[0]) - float(others.mean())) / max(spread, 1e-6)
        if z >= z_min:
            return decision
        return MatchDecision("review", decision.student_id, decision.similarity, decision.runner_up)

    gate.__name__ = f"roster_z>={z_min:g}" + (f"/top{cohort}" if cohort else "")
    return gate


def explore_mean_floor(floor: float) -> Gate:
    """Accept only when the mean of the best student's photo similarities also reaches `floor`."""

    def gate(
        decision: MatchDecision,
        _scores: np.ndarray,
        _ids: Sequence[uuid.UUID],
        photo: np.ndarray,
    ) -> MatchDecision:
        if decision.outcome != "accept":
            return decision
        if float(photo[0].mean()) >= floor:
            return decision
        return MatchDecision("review", decision.student_id, decision.similarity, decision.runner_up)

    gate.__name__ = f"mean_floor>={floor:g}"
    return gate


def two_photo_agreement(thresholds: Thresholds) -> Gate:

    def gate(
        decision: MatchDecision,
        _scores: np.ndarray,
        _ids: Sequence[uuid.UUID],
        photo: np.ndarray,
    ) -> MatchDecision:
        return require_agreement(decision, two_best_mean(photo[0].tolist()), thresholds)

    gate.__name__ = "two_photo_agreement"
    return gate


POLICIES: dict[str, Policy] = {
    BASELINE.name: BASELINE,
    "two_photo": Policy(
        "two_photo",
        gates=(two_photo_agreement(BASELINE.thresholds),),
        note="MATCH_TWO_PHOTO_AGREEMENT=true (R-AGREE)",
    ),
    "mean": Policy("mean", combine="mean", note="MATCH_COMBINE=mean at 0.47 / 0.39"),
    "centroid": Policy("centroid", combine="centroid", note="MATCH_COMBINE=centroid at 0.47 / 0.39"),
}


def explore_two_best(accept_floor: float, review_floor: float | None = None) -> Gate:

    def gate(
        decision: MatchDecision,
        _scores: np.ndarray,
        _ids: Sequence[uuid.UUID],
        photo: np.ndarray,
    ) -> MatchDecision:
        if decision.outcome == "reject":
            return decision
        two_best = float(np.sort(photo[0])[-2:].mean())
        if review_floor is not None and two_best < review_floor:
            return MatchDecision("reject", None, decision.similarity, decision.runner_up)
        if decision.outcome == "accept" and two_best < accept_floor:
            return MatchDecision("review", decision.student_id, decision.similarity, decision.runner_up)
        return decision

    gate.__name__ = f"two_best>={accept_floor:g}" + (f"/review>={review_floor:g}" if review_floor else "")
    return gate


def explore_quality_gate(spec: str) -> Callable[[np.ndarray], bool]:
    limits = [None if value == "-" else float(value) for value in spec.split(":")]
    limits += [None] * (4 - len(limits))
    min_size, min_sharp, min_bright, max_yaw = limits
    field = {name: i for i, name in enumerate(QUALITY_FIELDS)}

    def keep(quality: np.ndarray) -> bool:
        if np.isnan(quality).any():
            return True
        if min_size is not None and quality[field["face_size"]] < min_size:
            return False
        if min_sharp is not None and quality[field["sharpness"]] < min_sharp:
            return False
        if min_bright is not None and quality[field["brightness"]] < min_bright:
            return False
        return not (max_yaw is not None and quality[field["yaw"]] > max_yaw)

    keep.__name__ = f"qgate:{spec}"
    return keep


def auto_mark_level(level: float, *, on: str = "s1") -> Gate:

    def gate(
        decision: MatchDecision,
        _scores: np.ndarray,
        _ids: Sequence[uuid.UUID],
        photo: np.ndarray,
    ) -> MatchDecision:
        if decision.outcome != "accept":
            return decision
        score = decision.similarity if on == "s1" else two_best_mean(photo[0].tolist())
        if score >= level:
            return decision
        return MatchDecision("review", decision.student_id, decision.similarity, decision.runner_up)

    gate.__name__ = f"level>={level:g}" + ("" if on == "s1" else f"/{on}")
    return gate


def get(name: str) -> Policy:
    if name in POLICIES:
        return POLICIES[name]
    combine, accept, review = "max", BASELINE.accept, BASELINE.review
    gates: list[Gate] = []
    prep: str | None = None
    keep_face: Callable[[np.ndarray], bool] | None = None
    live_min_face: float | None = None
    agreement = False
    levels: list[Gate] = []
    for part in name.split("+"):
        if part.startswith("z:"):
            values = part[2:].split(":")
            gates.append(
                explore_roster_z(float(values[0]), cohort=int(values[1]) if len(values) > 1 else None)
            )
        elif part.startswith("top2floor:"):
            values = [float(v) for v in part.removeprefix("top2floor:").split(":")]
            gates.append(explore_two_best(values[0], values[1] if len(values) > 1 else None))
        elif part.startswith("meanfloor:"):
            gates.append(explore_mean_floor(float(part.split(":")[1])))
        elif part.startswith("prep="):
            prep = part.removeprefix("prep=")
        elif part.startswith("keep="):
            live_min_face = float(part.removeprefix("keep="))
        elif part.startswith("qgate:"):
            keep_face = explore_quality_gate(part.removeprefix("qgate:"))
        elif "@" in part:
            combine, thresholds = part.split("@")
            accept_text, review_text = thresholds.split("/")
            accept, review = float(accept_text), float(review_text)
        elif part in ("max", "mean", "centroid", "median", "top2mean"):
            combine = part
        elif part == "agree":
            agreement = True
        elif part.startswith("level:"):
            values = part.removeprefix("level:").split(":")
            levels.append(auto_mark_level(float(values[0]), on=values[1] if len(values) > 1 else "s1"))
        else:
            raise SystemExit(f"unknown policy {name!r}; registered: {', '.join(POLICIES)}")
    if agreement:
        gates.append(two_photo_agreement(Thresholds(accept=accept, review=review, margin=BASELINE.margin)))
    gates.extend(levels)
    return Policy(
        name,
        combine=combine,
        accept=accept,
        review=review,
        gates=tuple(gates),
        note="exploration",
        prep=prep,
        keep_face=keep_face,
        live_min_face=live_min_face,
    )
