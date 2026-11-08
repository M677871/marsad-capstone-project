"""Enrollment quality gate: what it refuses, what it catches, and what that is worth.

    cd marsad/ML
    python evaluation/quality_benchmark.py --out ../docs/ml_pipeline_results.json

The gate (`mrsad_ml/quality/`) refuses an enrollment photo that is too small, blurred, dark,
overexposed, washed out, turned away or tilted, with a reason the director can act on. This is
experiment R-QUALITY in docs/ML_PIPELINE.md. Three questions, on the recognition benchmark's LFW
set and the platform's enrollment rule (three single-face photos, every pair >= 0.60):

1. **Ordinary photos.** How the measurements are spread over every single-face photo in the set,
   how many the gate would refuse, and whether the photos it refuses are worse photos (lower
   similarity to the same person's other photos).
2. **Degraded photos.** Each enrolled student's first enrollment photo is degraded six ways and
   run through the platform's own detection and embedding. How often does the platform already
   refuse it (no face, or the batch fails the consistency rule)? How often does the gate catch
   the rest, and with which reason?
3. **What it is worth.** Rosters enrolled with the degraded photo wherever the platform would
   have accepted it ("no gate") and wherever the gate would also have let it through ("gate"),
   against the same rosters enrolled from clean photos. A refused photo is retaken, so the clean
   photo stands in for the retake.

The degradations are synthetic (PIL, on the whole photograph), so (2) and (3) say what the gate
can catch and what a bad photo costs, not how often classroom photos are bad. Detection, quality
and vectors of the degraded photos are cached next to the benchmark's other caches.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from harness import faces, lfw  # noqa: E402
from mrsad_ml import FaceEmbedder, MtcnnFaceDetector, QualityConfig, Thresholds  # noqa: E402
from mrsad_ml import stack_faces as stack  # noqa: E402
from mrsad_ml.evaluation import metrics  # noqa: E402
from mrsad_ml import FaceQuality  # noqa: E402
from mrsad_ml import judge_quality as judge  # noqa: E402
from mrsad_ml import measure_quality as measure  # noqa: E402

ACCEPT, REVIEW, MARGIN = 0.47, 0.39, 0.05
CONFIRM_K, CONFIRM_WINDOW = 3, 10.0
ENROLL_PHOTOS, ENROLL_CONSISTENCY = 3, 0.60

#: name -> what is done to the whole photograph.
DEGRADATIONS: dict[str, Callable[[Image.Image], Image.Image]] = {
    "blurred": lambda image: image.filter(ImageFilter.GaussianBlur(radius=3)),
    "dark": lambda image: ImageEnhance.Brightness(image).enhance(0.2),
    "overexposed": lambda image: ImageEnhance.Brightness(image).enhance(2.6),
    "washed_out": lambda image: ImageEnhance.Contrast(image).enhance(0.25),
    "small": lambda image: image.resize(
        (round(image.width * 0.4), round(image.height * 0.4)), Image.Resampling.BILINEAR
    ),
    "tilted": lambda image: image.rotate(35, resample=Image.Resampling.BILINEAR),
}

MEASURES = ("face_size", "sharpness", "brightness", "contrast", "yaw", "roll", "probability")


def _percentiles(values: np.ndarray) -> dict[str, float]:
    points = (0.5, 1, 2, 5, 50, 95, 98, 99, 99.5)
    return {f"p{p:g}": round(float(np.percentile(values, p)), 4) for p in points}


def clean_quality(evalset: lfw.EvalSet, found: list[faces.ImageDetections], detector: MtcnnFaceDetector,
                  cache: Path) -> dict[int, FaceQuality]:
    """The measurements of every single-face photo's subject, cached."""
    path = cache / f"quality-clean-{evalset.fingerprint}.json"
    if path.is_file():
        return {int(k): FaceQuality(**v) for k, v in json.loads(path.read_text(encoding="utf-8")).items()}
    out: dict[int, FaceQuality] = {}
    for index, row in enumerate(found):
        if not row.single:
            continue
        face = row.faces[0]
        with Image.open(evalset.paths[index]) as handle:
            crop = detector.crop(handle.convert("RGB"), face.box)
        out[index] = measure(crop, face.box, face.landmarks, face.probability)
    path.write_text(json.dumps({k: asdict(v) for k, v in out.items()}), encoding="utf-8")
    return out


def degraded(
    name: str,
    evalset: lfw.EvalSet,
    students: list[metrics.Enrolled],
    detector: MtcnnFaceDetector,
    embedder: FaceEmbedder,
    cache: Path,
) -> tuple[list[dict[str, object]], np.ndarray]:
    """Per student: what detection found on the degraded first photo, and its vector (zero if none)."""
    json_path = cache / f"quality-{name}-{evalset.fingerprint}.json"
    npz_path = cache / f"quality-{name}-{evalset.fingerprint}.npz"
    if json_path.is_file() and npz_path.is_file():
        return json.loads(json_path.read_text(encoding="utf-8")), np.load(npz_path)["vectors"]
    records: list[dict[str, object]] = []
    vectors = np.zeros((len(students), 512), dtype=np.float32)
    started = time.monotonic()
    for position, student in enumerate(students):
        with Image.open(evalset.paths[student.enrollment[0]]) as handle:
            image = DEGRADATIONS[name](handle.convert("RGB"))
        found = detector.detect(image)
        record: dict[str, object] = {"faces": len(found)}
        if len(found) == 1:
            face = found[0]
            record["quality"] = asdict(measure(face.crop, face.box, face.landmarks, face.probability))
            vectors[position] = embedder.embed(stack(found)).numpy()[0]
        records.append(record)
        if position % 100 == 0:
            rate = (position + 1) / max(time.monotonic() - started, 1e-6)
            print(f"  {name}: {position + 1}/{len(students)} ({rate:.1f}/s)", file=sys.stderr, flush=True)
    json_path.write_text(json.dumps(records), encoding="utf-8")
    np.savez(npz_path, vectors=vectors)
    return records, vectors


def roster_metrics(vectors: np.ndarray, gallery: metrics.Gallery, unknown_pool: list[int],
                   identities: tuple[str, ...], mask: np.ndarray, combine: str, rosters: int) -> dict[str, object]:
    thresholds = Thresholds(accept=ACCEPT, review=REVIEW, margin=MARGIN)
    tally, used = metrics.identification(
        vectors, gallery, unknown_pool, thresholds, roster_size=30, rosters=rosters, unknown_per_roster=60,
        combine=combine,
    )
    small = tally.as_dict()
    session = metrics.sessions(
        vectors, mask, used[: rosters // 4], identities, thresholds, confirm_k=CONFIRM_K,
        window_seconds=CONFIRM_WINDOW, combine=combine,
    )
    return {
        "true_accept_rate": small["true_accept_rate"],
        "accept_wrong": small["genuine"].get("accept_wrong", 0),  # type: ignore[union-attr]
        "genuine_to_review_rate": small["genuine_to_review_rate"],
        "false_reject_rate": small["false_reject_rate"],
        "unknown_accept_rate": small["unknown_accept_rate"],
        "unknown_review_rate": small["unknown_review_rate"],
        "sessions_not_marked": session["not_marked_in_60s"],
        "sessions_marked_as_someone_else": session["marked_as_someone_else"],
        "outsiders_marked": session["outsiders_marked_as_a_student"],
        "outsider_sessions": session["outsider_sessions"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--cache-dir", type=Path, default=faces.default_cache_dir())
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--rosters", type=int, default=400)
    parser.add_argument("--combine", nargs="+", default=["max", "mean"])
    parser.add_argument("--label", default="quality-gate")
    args = parser.parse_args()

    started = time.monotonic()
    config = QualityConfig()
    evalset = lfw.build()
    detector = MtcnnFaceDetector()
    embedder = FaceEmbedder.stock_vggface2(torch_threads=args.threads)
    found = faces.detections(evalset, detector, args.cache_dir, label="detect")
    vectors, mask = faces.embeddings(
        evalset, found, faces.platform_crop(detector), embedder.embed, args.cache_dir,
        variant="baseline", model_version=embedder.info.model_version, label="baseline",
    )
    single = [row.single for row in found]
    gallery = metrics.build_gallery(
        vectors, mask, evalset.identities, evalset.enrollable, single, photos=ENROLL_PHOTOS,
        consistency=ENROLL_CONSISTENCY,
    )
    students = gallery.enrolled
    unknown_pool = [i for i, person in enumerate(evalset.enrollable) if not person and mask[i]]

    # ---- 1. ordinary photos ------------------------------------------------------------------
    clean = clean_quality(evalset, found, detector, args.cache_dir)
    table = {m: np.asarray([getattr(q, m) for q in clean.values()], dtype=np.float64) for m in MEASURES}
    table["roll"] = np.abs(table["roll"])
    verdicts = {index: judge(quality, config) for index, quality in clean.items()}
    refused = {index for index, verdict in verdicts.items() if not verdict.ok}
    reasons = Counter(reason for verdict in verdicts.values() for reason in verdict.reasons)

    # Are the refused photos worse? Their mean similarity to the same person's other photos.
    photos_of: dict[str, list[int]] = {}
    for index, name in enumerate(evalset.identities):
        if mask[index] and evalset.enrollable[index]:
            photos_of.setdefault(name, []).append(index)

    def own_similarity(index: int) -> float | None:
        others = [j for j in photos_of.get(evalset.identities[index], []) if j != index]
        return float(np.mean(vectors[others] @ vectors[index])) if others else None

    people = [i for i in clean if evalset.enrollable[i]]
    passed_sim = [s for i in people if i not in refused and (s := own_similarity(i)) is not None]
    refused_sim = [s for i in people if i in refused and (s := own_similarity(i)) is not None]
    enrollment_photos = [i for student in students for i in student.enrollment]
    ordinary = {
        "photos": len(clean),
        "measurements": {m: _percentiles(values) for m, values in table.items()},
        "gate": {k: v for k, v in asdict(config).items()},
        "refused": len(refused),
        "refused_rate": len(refused) / max(1, len(clean)),
        "refused_by_reason": dict(sorted(reasons.items())),
        "enrollment_photos": len(enrollment_photos),
        "enrollment_photos_refused": sum(1 for i in enrollment_photos if i in refused),
        "students_with_a_refused_enrollment_photo": sum(
            1 for student in students if any(i in refused for i in student.enrollment)
        ),
        "students": len(students),
        "own_similarity_passed_mean": float(np.mean(passed_sim)) if passed_sim else None,
        "own_similarity_refused_mean": float(np.mean(refused_sim)) if refused_sim else None,
    }
    print(json.dumps(ordinary, indent=1), file=sys.stderr)

    # ---- 2 and 3. degraded photos --------------------------------------------------------------
    results: dict[str, object] = {}
    baseline_by_combine = {
        combine: roster_metrics(vectors, gallery, unknown_pool, evalset.identities, mask, combine, args.rosters)
        for combine in args.combine
    }
    for name in DEGRADATIONS:
        records, degraded_vectors = degraded(name, evalset, students, detector, embedder, args.cache_dir)
        extended = np.vstack([vectors, degraded_vectors])
        outcome: Counter[str] = Counter()
        gate_reasons: Counter[str] = Counter()
        no_gate: list[metrics.Enrolled] = []
        with_gate: list[metrics.Enrolled] = []
        for position, (student, record) in enumerate(zip(students, records, strict=True)):
            row = len(vectors) + position
            swapped = replace(student, enrollment=(row, *student.enrollment[1:]))
            if record["faces"] == 0:
                outcome["platform_refuses_no_face"] += 1
                no_gate.append(student)
                with_gate.append(student)
                continue
            if record["faces"] != 1:
                outcome["platform_refuses_several_faces"] += 1
                no_gate.append(student)
                with_gate.append(student)
                continue
            weakest = min(
                float(extended[a] @ extended[b])
                for k, a in enumerate(swapped.enrollment)
                for b in swapped.enrollment[k + 1 :]
            )
            verdict = judge(FaceQuality(**record["quality"]), config)  # type: ignore[arg-type]
            gate_reasons.update(verdict.reasons)
            if weakest < ENROLL_CONSISTENCY:
                outcome["platform_refuses_inconsistent"] += 1
                outcome["...and_gate_would_refuse" if not verdict.ok else "...and_gate_would_pass"] += 1
                no_gate.append(student)
                with_gate.append(student)
                continue
            no_gate.append(swapped)
            if verdict.ok:
                outcome["platform_accepts_gate_passes"] += 1
                with_gate.append(swapped)
            else:
                outcome["platform_accepts_gate_refuses"] += 1
                with_gate.append(student)
        accepted = outcome["platform_accepts_gate_passes"] + outcome["platform_accepts_gate_refuses"]
        entry: dict[str, object] = {
            "students": len(students),
            "outcomes": dict(sorted(outcome.items())),
            "gate_catch_rate_where_platform_accepts": outcome["platform_accepts_gate_refuses"] / max(1, accepted),
            "gate_reasons": dict(sorted(gate_reasons.items())),
            "metrics": {},
        }
        for combine in args.combine:
            entry["metrics"][combine] = {  # type: ignore[index]
                "clean": baseline_by_combine[combine],
                "no_gate": roster_metrics(
                    extended, replace(gallery, enrolled=no_gate), unknown_pool, evalset.identities,
                    np.concatenate([mask, np.zeros(len(students), dtype=bool)]), combine, args.rosters,
                ),
                "gate": roster_metrics(
                    extended, replace(gallery, enrolled=with_gate), unknown_pool, evalset.identities,
                    np.concatenate([mask, np.zeros(len(students), dtype=bool)]), combine, args.rosters,
                ),
            }
        results[name] = entry
        print(f"{name}: {json.dumps(entry['outcomes'])}", file=sys.stderr, flush=True)

    result = {
        "label": args.label,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "eval_set": evalset.fingerprint,
        "settings": {
            "match_accept": ACCEPT, "match_review": REVIEW, "match_margin": MARGIN, "rosters": args.rosters,
            "roster_size": 30, "session_rosters": args.rosters // 4, "combine": args.combine,
        },
        "ordinary_photos": ordinary,
        "degraded": results,
        "seconds": round(time.monotonic() - started, 1),
    }
    print(json.dumps(result, indent=1))
    if args.out:
        existing = json.loads(args.out.read_text(encoding="utf-8")) if args.out.is_file() else {}
        existing[args.label] = result
        args.out.write_text(json.dumps(existing, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
