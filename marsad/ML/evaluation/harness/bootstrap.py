"""Confidence intervals that respect who the data comes from: the identity-cluster bootstrap.

A person's queries are not independent of each other (the same face, often the same photo shoot),
so resampling single queries would make every interval too narrow. Each resample draws whole
people with replacement, and a person drawn twice counts twice. The 95% interval is the 2.5th and
97.5th percentile over the resamples.

Two uses:

* `rate`: one rate with its interval, from per-person counts (numerator, denominator);
* `paired`: the difference between two policies decided on the SAME queries, resampled together,
  which is far tighter than comparing two separate intervals. A difference is beyond noise when
  its interval excludes zero.

`weighted_far_threshold` and `tar_at_far` do the same for verification, where a resample weights
every pair by its two people's multiplicities.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass

import numpy as np

RESAMPLES = 1000
SEED = 20261102


@dataclass(frozen=True)
class Estimate:
    value: float
    low: float
    high: float
    #: How many clusters (people) and units (queries, sessions) are behind it.
    clusters: int
    units: int

    def as_dict(self, digits: int = 6) -> dict[str, float | int]:
        return {
            "value": round(self.value, digits),
            "ci95": [round(self.low, digits), round(self.high, digits)],
            "clusters": self.clusters,
            "units": self.units,
        }

    @property
    def half_width(self) -> float:
        return (self.high - self.low) / 2


def _group(clusters: Sequence[Hashable], *columns: np.ndarray) -> tuple[np.ndarray, ...]:
    """Sum each column per cluster; returns one array per column, clusters in first-seen order."""
    order: dict[Hashable, int] = {}
    ids = np.fromiter(
        (order.setdefault(c, len(order)) for c in clusters), dtype=np.int64, count=len(clusters)
    )
    return tuple(
        np.bincount(ids, weights=column.astype(np.float64), minlength=len(order)) for column in columns
    )


def _weights(clusters: int, resamples: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.multinomial(clusters, np.full(clusters, 1.0 / clusters), size=resamples).astype(np.float64)


def rate(
    clusters: Sequence[Hashable],
    hits: np.ndarray,
    totals: np.ndarray | None = None,
    *,
    resamples: int = RESAMPLES,
    seed: int = SEED,
) -> Estimate:
    """hits[i] / totals[i] summed over units, with an identity-cluster bootstrap interval.

    `totals` defaults to one per unit (a plain proportion)."""
    hits = np.asarray(hits, dtype=np.float64)
    totals = np.ones_like(hits) if totals is None else np.asarray(totals, dtype=np.float64)
    if hits.size == 0:
        return Estimate(float("nan"), float("nan"), float("nan"), 0, 0)
    num, den = _group(clusters, hits, totals)
    value = float(num.sum() / den.sum()) if den.sum() else float("nan")
    w = _weights(num.size, resamples, seed)
    sampled_den = w @ den
    with np.errstate(invalid="ignore", divide="ignore"):
        sampled = (w @ num) / sampled_den
    sampled = sampled[np.isfinite(sampled)]
    low, high = np.percentile(sampled, [2.5, 97.5]) if sampled.size else (np.nan, np.nan)
    return Estimate(value, float(low), float(high), int(num.size), int(hits.size))


def paired(
    clusters: Sequence[Hashable],
    hits_a: np.ndarray,
    hits_b: np.ndarray,
    totals: np.ndarray | None = None,
    *,
    resamples: int = RESAMPLES,
    seed: int = SEED,
) -> Estimate:
    """rate(b) - rate(a) on the same units, resampled together (b minus a)."""
    hits_a = np.asarray(hits_a, dtype=np.float64)
    hits_b = np.asarray(hits_b, dtype=np.float64)
    totals = np.ones_like(hits_a) if totals is None else np.asarray(totals, dtype=np.float64)
    if hits_a.size == 0:
        return Estimate(float("nan"), float("nan"), float("nan"), 0, 0)
    num_a, num_b, den = _group(clusters, hits_a, hits_b, totals)
    value = float((num_b.sum() - num_a.sum()) / den.sum()) if den.sum() else float("nan")
    w = _weights(den.size, resamples, seed)
    sampled_den = w @ den
    with np.errstate(invalid="ignore", divide="ignore"):
        sampled = ((w @ num_b) - (w @ num_a)) / sampled_den
    sampled = sampled[np.isfinite(sampled)]
    low, high = np.percentile(sampled, [2.5, 97.5]) if sampled.size else (np.nan, np.nan)
    return Estimate(value, float(low), float(high), int(den.size), int(hits_a.size))


@dataclass(frozen=True)
class PairSet:
    """Every pair of a set of vectors, for verification: scores and the two people of each pair."""

    genuine: np.ndarray
    genuine_person: np.ndarray
    impostor: np.ndarray
    impostor_a: np.ndarray
    impostor_b: np.ndarray
    people: int


def pair_set(vectors: np.ndarray, persons: np.ndarray, genuine_ok: np.ndarray) -> PairSet:
    """All pairs among `vectors` (unit rows). `persons` are integer person ids; `genuine_ok`
    marks the rows whose same-person pairs count (strangers have one photo, so none anyway)."""
    matrix = vectors @ vectors.T
    upper = np.triu_indices(len(vectors), k=1)
    scores = matrix[upper].astype(np.float64)
    a, b = persons[upper[0]], persons[upper[1]]
    same = a == b
    keep = same & genuine_ok[upper[0]]
    return PairSet(
        genuine=scores[keep],
        genuine_person=a[keep],
        impostor=scores[~same],
        impostor_a=a[~same],
        impostor_b=b[~same],
        people=int(persons.max()) + 1 if persons.size else 0,
    )


def _far_threshold(sorted_scores: np.ndarray, sorted_weights: np.ndarray, far: float) -> float:
    """The lowest threshold whose weighted false-accept rate (scores strictly above) is <= far."""
    total = sorted_weights.sum()
    allowed = far * total
    # Weight strictly above each position, scanning from the top.
    above = np.cumsum(sorted_weights[::-1])[::-1] - sorted_weights
    # The first (lowest) position whose weight above is within the allowance.
    index = int(np.searchsorted(-above, -allowed, side="left"))
    index = min(max(index, 0), sorted_scores.size - 1)
    return float(sorted_scores[index])


def verification(
    pairs: PairSet,
    *,
    fars: Sequence[float] = (0.001, 0.01),
    resamples: int = 200,
    seed: int = SEED,
) -> dict[str, object]:
    """TAR at each FAR (threshold found on the resample's own impostors) and the EER, with
    person-cluster intervals."""
    order = np.argsort(pairs.impostor, kind="stable")
    imp_sorted = pairs.impostor[order]
    imp_a, imp_b = pairs.impostor_a[order], pairs.impostor_b[order]
    grid = np.linspace(-0.2, 1.0, 2401)
    rng = np.random.default_rng(seed)

    def evaluate(person_weight: np.ndarray) -> dict[str, float]:
        gw = person_weight[pairs.genuine_person]
        iw = person_weight[imp_a] * person_weight[imp_b]
        out: dict[str, float] = {}
        for far in fars:
            threshold = _far_threshold(imp_sorted, iw, far)
            out[f"tar_at_far_{far}"] = float(gw[pairs.genuine > threshold].sum() / gw.sum())
            out[f"threshold_at_far_{far}"] = threshold
        # EER on a fixed grid: FAR(t) = weight of impostors >= t, FRR(t) = genuine < t.
        imp_cum = np.concatenate([[0.0], np.cumsum(iw)])
        positions = np.searchsorted(imp_sorted, grid, side="left")
        far_t = (imp_cum[-1] - imp_cum[positions]) / imp_cum[-1]
        g_order = np.argsort(pairs.genuine, kind="stable")
        g_sorted, g_w = pairs.genuine[g_order], gw[g_order]
        g_cum = np.concatenate([[0.0], np.cumsum(g_w)])
        frr_t = g_cum[np.searchsorted(g_sorted, grid, side="left")] / g_cum[-1]
        crossing = int(np.argmin(np.abs(far_t - frr_t)))
        out["eer"] = float((far_t[crossing] + frr_t[crossing]) / 2)
        out["eer_threshold"] = float(grid[crossing])
        return out

    point = evaluate(np.ones(pairs.people))
    samples = [
        evaluate(rng.multinomial(pairs.people, np.full(pairs.people, 1.0 / pairs.people)).astype(np.float64))
        for _ in range(resamples)
    ]
    result: dict[str, object] = {
        "genuine_pairs": int(pairs.genuine.size),
        "impostor_pairs": int(pairs.impostor.size),
        "people": pairs.people,
    }
    for key, value in point.items():
        values = np.asarray([s[key] for s in samples])
        result[key] = {
            "value": round(value, 6),
            "ci95": [
                round(float(np.percentile(values, 2.5)), 6),
                round(float(np.percentile(values, 97.5)), 6),
            ],
        }
    return result
