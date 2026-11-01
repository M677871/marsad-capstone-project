"""Aligned LFW evaluation of the fine-tuned checkpoint against stock VGGFace2 (plan §10).

Why this exists: the notebook's recorded numbers (87.90% accuracy, EER 12.32% at cosine 0.218)
were measured with **no face detection and no alignment** — 250x250 images were resized straight
to 160x160. Every threshold in the platform depends on what a similarity score means, so those
numbers are not a valid basis for calibration. This script runs the standard LFW 10-fold
protocol with real MTCNN alignment, the same preprocessing the platform uses at run time, and
the same code path (`mrsad_ml`) rather than a re-implementation.

It never trains anything and never writes an image anywhere.

    python evaluation/evaluate_lfw_aligned.py --out ../docs/ml_evaluation_results.json

It writes the raw numbers as JSON; docs/ML_EVALUATION.md is the human-readable write-up of them.

    --limit N       a representative sample of N pairs, strided across the folds (smoke run)
    --margin-scan   also scan MTCNN margins on fold 1 to pick the crop margin
    --models        finetuned,vggface2 (default: both)

LFW is downloaded through scikit-learn's fetcher, which needs no credentials. The images are
then streamed from the downloaded `lfw_funneled/` tree one at a time: loading all 12 000 at full
resolution as arrays would need ~9 GB of RAM.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mrsad_ml import IMAGE_SIZE, FaceEmbedder  # noqa: E402
from mrsad_ml import MtcnnFaceDetector as FaceDetector  # noqa: E402

DEFAULT_CHECKPOINT = Path(__file__).resolve().parents[1] / "finetuned_facenet_arcface_final.pth"
CHUNK = 64


# --------------------------------------------------------------------------------------------
# The LFW pair protocol
# --------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Pair:
    left: Path
    right: Path
    same: bool
    fold: int


def lfw_home() -> Path:
    """Download LFW if needed (no credentials) and return the directory holding it."""
    from sklearn.datasets import fetch_lfw_pairs

    try:  # the fetcher's own download step, without materialising any image arrays
        from sklearn.datasets._lfw import _check_fetch_lfw

        home, _ = _check_fetch_lfw(funneled=True, download_if_missing=True)[:2]
        return Path(home)
    except (ImportError, TypeError, ValueError):
        # Private helper moved or changed shape: fall back to the public API at the smallest
        # size that still triggers the download, and discard what it returns.
        fetch_lfw_pairs(subset="train", funneled=True, color=False, resize=0.25)
        for candidate in (
            Path.home() / "scikit_learn_data" / "lfw_home",
            Path.home() / "scikit_learn_data" / "lfw_home" / "lfw_funneled",
        ):
            if candidate.is_dir():
                return candidate if candidate.name == "lfw_home" else candidate.parent
        raise RuntimeError("LFW downloaded but lfw_home could not be located") from None


def read_pairs(home: Path) -> list[Pair]:
    """Parse the official `pairs.txt`: 10 folds x (300 matched + 300 mismatched)."""
    pairs_file = home / "pairs.txt"
    images = home / "lfw_funneled"
    if not pairs_file.is_file() or not images.is_dir():
        raise RuntimeError(f"expected {pairs_file} and {images}")

    def path_for(name: str, index: str) -> Path:
        return images / name / f"{name}_{int(index):04d}.jpg"

    lines = pairs_file.read_text(encoding="utf-8").splitlines()
    folds, per_fold = (int(value) for value in lines[0].split())
    pairs: list[Pair] = []
    cursor = 1
    for fold in range(folds):
        for _ in range(per_fold):  # matched
            name, left, right = lines[cursor].split("\t")
            pairs.append(Pair(path_for(name, left), path_for(name, right), True, fold))
            cursor += 1
        for _ in range(per_fold):  # mismatched
            left_name, left, right_name, right = lines[cursor].split("\t")
            pairs.append(Pair(path_for(left_name, left), path_for(right_name, right), False, fold))
            cursor += 1
    return pairs


# --------------------------------------------------------------------------------------------
# Alignment + embedding
# --------------------------------------------------------------------------------------------
@dataclass
class DetectionStats:
    total: int = 0
    detected: int = 0

    @property
    def fallback_rate(self) -> float:
        return 0.0 if not self.total else (self.total - self.detected) / self.total


def _fallback_crop(image: Image.Image) -> torch.Tensor:
    """When MTCNN finds nothing, use the funneled image's centre.

    LFW's deep-funneled images are already globally aligned with the face near the middle, so a
    centre crop is a reasonable stand-in. Dropping the pair instead would quietly change the
    protocol and make the accuracy incomparable, so every fallback is counted and reported.
    """
    width, height = image.size
    side = min(width, height) * 0.7
    left, top = (width - side) / 2, (height - side) / 2
    crop = image.convert("RGB").crop((left, top, left + side, top + side))
    crop = crop.resize((IMAGE_SIZE, IMAGE_SIZE), Image.BILINEAR)
    return torch.from_numpy(np.asarray(crop, dtype=np.float32)).permute(2, 0, 1)


def align(paths: Sequence[Path], detector: FaceDetector, stats: DetectionStats) -> torch.Tensor:
    crops = []
    for path in paths:
        with Image.open(path) as handle:
            image = handle.convert("RGB")
        faces = detector.detect(image)
        stats.total += 1
        if faces:
            stats.detected += 1
            crops.append(faces[0].crop)  # most confident detection
        else:
            crops.append(_fallback_crop(image))
    return torch.stack(crops)


def chunks(items: Sequence[Path], size: int) -> Iterator[Sequence[Path]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def similarities(
    pairs: Sequence[Pair],
    detector: FaceDetector,
    embedders: dict[str, FaceEmbedder],
    *,
    progress: str = "",
) -> tuple[dict[str, np.ndarray], DetectionStats]:
    """Cosine similarity for every pair, under each model.

    Detection runs **once** and its crops are embedded by every model, so the comparison is
    strictly like-for-like and the expensive half is not repeated.
    """
    flat = [path for pair in pairs for path in (pair.left, pair.right)]
    stats = DetectionStats()
    scores: dict[str, list[float]] = {name: [] for name in embedders}
    started = time.monotonic()

    for index, batch in enumerate(chunks(flat, CHUNK)):
        crops = align(batch, detector, stats)
        for name, embedder in embedders.items():
            vectors = embedder.embed(crops)
            left, right = vectors[0::2], vectors[1::2]
            scores[name].extend((left * right).sum(dim=1).tolist())
        if progress and index % 10 == 0:
            done = min((index + 1) * CHUNK, len(flat))
            rate = done / max(time.monotonic() - started, 1e-6)
            print(
                f"  {progress}: {done}/{len(flat)} images ({rate:.1f}/s)",
                file=sys.stderr,
                flush=True,
            )

    return {name: np.asarray(values, dtype=np.float64) for name, values in scores.items()}, stats


# --------------------------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------------------------
@dataclass
class Metrics:
    model: str
    model_version: str
    pairs: int
    accuracy_mean: float
    accuracy_std: float
    threshold_mean: float
    eer: float
    eer_threshold: float
    tar_at_far_1pct: float
    threshold_at_far_1pct: float
    tar_at_far_0_1pct: float
    threshold_at_far_0_1pct: float
    same_mean: float
    different_mean: float
    detection_fallback_rate: float


def _best_threshold(scores: np.ndarray, labels: np.ndarray) -> tuple[float, float]:
    """The threshold maximising accuracy, searched over the observed score values."""
    candidates = np.unique(scores)
    if candidates.size > 2000:  # a finer grid buys nothing and costs time
        candidates = np.quantile(candidates, np.linspace(0, 1, 2000))
    predictions = scores[None, :] >= candidates[:, None]
    accuracies = (predictions == labels[None, :]).mean(axis=1)
    best = int(np.argmax(accuracies))
    return float(candidates[best]), float(accuracies[best])


def ten_fold(scores: np.ndarray, labels: np.ndarray, folds: np.ndarray) -> tuple[float, float, float]:
    """Standard LFW protocol: the threshold comes from the other nine folds, every time."""
    unique = np.unique(folds)
    accuracies, thresholds = [], []
    for fold in unique:
        train, test = folds != fold, folds == fold
        if not train.any():
            # Only reachable with --limit, which cuts the run down to a single fold. The
            # threshold then comes from the same data it is scored on, so the number is
            # optimistic and is only ever used to check that the script runs.
            train = test
        threshold, _ = _best_threshold(scores[train], labels[train])
        accuracies.append(float(((scores[test] >= threshold) == labels[test]).mean()))
        thresholds.append(threshold)
    return float(np.mean(accuracies)), float(np.std(accuracies)), float(np.mean(thresholds))


def equal_error_rate(scores: np.ndarray, labels: np.ndarray) -> tuple[float, float]:
    if not labels.any() or labels.all():  # only reachable from a degenerate --limit run
        return float("nan"), float("nan")
    candidates = np.unique(scores)
    far = np.array([float((scores[~labels] >= t).mean()) for t in candidates])
    frr = np.array([float((scores[labels] < t).mean()) for t in candidates])
    index = int(np.argmin(np.abs(far - frr)))
    return float((far[index] + frr[index]) / 2), float(candidates[index])


def tar_at_far(scores: np.ndarray, labels: np.ndarray, target_far: float) -> tuple[float, float]:
    """True-accept rate at a fixed false-accept rate — the number that matters for enrolment."""
    impostors = np.sort(scores[~labels])
    if impostors.size == 0 or not labels.any():  # only reachable from a degenerate --limit run
        return float("nan"), float("nan")
    index = min(int(np.ceil((1 - target_far) * impostors.size)), impostors.size - 1)
    threshold = float(impostors[index])
    return float((scores[labels] >= threshold).mean()), threshold


def evaluate(
    name: str, version: str, scores: np.ndarray, labels: np.ndarray, folds: np.ndarray, fallback: float
) -> Metrics:
    accuracy, std, threshold = ten_fold(scores, labels, folds)
    eer, eer_threshold = equal_error_rate(scores, labels)
    # The threshold matters as much as the rate: MATCH_ACCEPT is set from it.
    tar_one_pct, threshold_one_pct = tar_at_far(scores, labels, 0.01)
    tar_tenth_pct, threshold_tenth_pct = tar_at_far(scores, labels, 0.001)
    return Metrics(
        model=name,
        model_version=version,
        pairs=int(scores.size),
        accuracy_mean=accuracy,
        accuracy_std=std,
        threshold_mean=threshold,
        eer=eer,
        eer_threshold=eer_threshold,
        tar_at_far_1pct=tar_one_pct,
        threshold_at_far_1pct=threshold_one_pct,
        tar_at_far_0_1pct=tar_tenth_pct,
        threshold_at_far_0_1pct=threshold_tenth_pct,
        same_mean=float(scores[labels].mean()),
        different_mean=float(scores[~labels].mean()),
        detection_fallback_rate=fallback,
    )


# --------------------------------------------------------------------------------------------
def build_embedders(which: Sequence[str], checkpoint: Path, threads: int) -> dict[str, FaceEmbedder]:
    built: dict[str, FaceEmbedder] = {}
    for name in which:
        if name == "finetuned":
            built[name] = FaceEmbedder.from_checkpoint(checkpoint, torch_threads=threads)
        elif name == "vggface2":
            built[name] = FaceEmbedder.stock_vggface2(torch_threads=threads)
        else:
            raise SystemExit(f"unknown model {name!r}")
        print(f"loaded {name}: version {built[name].info.model_version[:16]}…", file=sys.stderr)
    return built


def margin_scan(
    pairs: Sequence[Pair], embedders: dict[str, FaceEmbedder], margins: Sequence[int]
) -> list[dict[str, float | int | str]]:
    """How much the MTCNN crop margin matters, measured on one fold."""
    rows: list[dict[str, float | int | str]] = []
    labels = np.array([pair.same for pair in pairs])
    for margin in margins:
        detector = FaceDetector(margin=margin)
        scored, stats = similarities(pairs, detector, embedders, progress=f"margin {margin}")
        for name, scores in scored.items():
            _, accuracy = _best_threshold(scores, labels)
            eer, _ = equal_error_rate(scores, labels)
            rows.append(
                {
                    "margin": margin,
                    "model": name,
                    "accuracy": round(accuracy, 4),
                    "eer": round(eer, 4),
                    "fallback_rate": round(stats.fallback_rate, 4),
                }
            )
            print(f"  margin={margin} {name}: acc={accuracy:.4f} eer={eer:.4f}", file=sys.stderr)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--models", default="finetuned,vggface2")
    parser.add_argument("--limit", type=int, default=0, help="only the first N pairs")
    parser.add_argument("--margin", type=int, default=20)
    parser.add_argument("--margin-scan", action="store_true")
    parser.add_argument("--margins", default="0,14,20,32")
    parser.add_argument("--threads", type=int, default=0, help="torch threads (0 = default)")
    parser.add_argument("--out", type=Path, default=None, help="write the JSON results here")
    args = parser.parse_args()

    if not args.checkpoint.is_file() and "finetuned" in args.models:
        print(f"checkpoint not found: {args.checkpoint}", file=sys.stderr)
        return 2

    print("locating LFW (downloading on first run)…", file=sys.stderr)
    pairs = read_pairs(lfw_home())
    if args.limit:
        # Stride rather than truncate: LFW lists 300 matched pairs then 300 mismatched, per
        # fold, so a prefix would be all-matched and every rate would be undefined.
        pairs = pairs[:: max(1, len(pairs) // args.limit)][: args.limit]
    print(f"{len(pairs)} pairs across {len({p.fold for p in pairs})} folds", file=sys.stderr)

    embedders = build_embedders(args.models.split(","), args.checkpoint, args.threads)

    scan_rows: list[dict[str, float | int | str]] = []
    if args.margin_scan:
        fold_one = [pair for pair in pairs if pair.fold == 0]
        margins = [int(value) for value in args.margins.split(",")]
        print(f"margin scan on {len(fold_one)} pairs: {margins}", file=sys.stderr)
        scan_rows = margin_scan(fold_one, embedders, margins)

    print(f"full evaluation at margin={args.margin}…", file=sys.stderr)
    started = time.monotonic()
    detector = FaceDetector(margin=args.margin)
    scored, stats = similarities(pairs, detector, embedders, progress="evaluating")
    elapsed = time.monotonic() - started

    labels = np.array([pair.same for pair in pairs])
    folds = np.array([pair.fold for pair in pairs])
    results = [
        evaluate(name, embedders[name].info.model_version, scores, labels, folds, stats.fallback_rate)
        for name, scores in scored.items()
    ]

    payload = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "pairs": len(pairs),
        "margin": args.margin,
        "alignment": "MTCNN (facenet-pytorch), 160x160, post_process=False",
        "normalisation": "(x/255 - 0.5) / 0.5",
        "detection_fallback_rate": round(stats.fallback_rate, 4),
        "seconds": round(elapsed, 1),
        "images_per_second": round(2 * len(pairs) / max(elapsed, 1e-6), 2),
        "torch_threads": torch.get_num_threads(),
        "margin_scan": scan_rows,
        "results": [asdict(metrics) for metrics in results],
        # The raw similarities, so any other operating point can be recalculated later without
        # spending another half hour of CPU on detection.
        "scores": {
            "labels": [int(pair.same) for pair in pairs],
            "folds": [pair.fold for pair in pairs],
            **{name: [round(value, 6) for value in values] for name, values in scored.items()},
        },
    }

    for metrics in results:
        print(
            f"\n{metrics.model}: accuracy {metrics.accuracy_mean:.4f} ± {metrics.accuracy_std:.4f} | "
            f"EER {metrics.eer:.4f} @ {metrics.eer_threshold:.3f} | "
            f"TAR@FAR=0.1% {metrics.tar_at_far_0_1pct:.4f}"
        )

    if args.out:
        args.out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\nwrote {args.out}", file=sys.stderr)
    else:
        print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
