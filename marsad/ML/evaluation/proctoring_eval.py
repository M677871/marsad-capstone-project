from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from harness import bootstrap, faces, proctoring, scenarios  # noqa: E402

from mrsad_ml import ALL_TYPES, Durations, MtcnnFaceDetector, YoloObjectDetector  # noqa: E402


def _counts(results: list[proctoring.ClipResult], kind: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:

    def wanted(event_type: str) -> bool:
        return kind == "all" or event_type == kind

    tp = np.asarray([sum(1 for m in r.matched if wanted(m[0])) for r in results], dtype=np.float64)
    fp = np.asarray([sum(1 for e in r.false_alerts if wanted(e.type)) for r in results], dtype=np.float64)
    fn = np.asarray([sum(1 for m in r.missed if wanted(m.type)) for r in results], dtype=np.float64)
    return tp, fp, fn


def split_summary(
    results: list[proctoring.ClipResult], participants: list[str], resamples: int
) -> dict[str, object]:
    hours = np.asarray([r.monitored_seconds / 3600 for r in results])
    out: dict[str, object] = {
        "clips": len(results),
        "participants": len(set(participants)),
        "monitored_hours": round(float(hours.sum()), 4),
    }
    one_cluster = len(set(participants)) < 2

    def estimate(hits: np.ndarray, totals: np.ndarray) -> dict[str, object] | None:
        if totals.sum() == 0:
            return None
        est = bootstrap.rate(participants, hits, totals, resamples=resamples)
        row = est.as_dict()
        if one_cluster:
            row["ci95"] = None
        return row

    for kind in (*ALL_TYPES, "all"):
        tp, fp, fn = _counts(results, kind)
        delays = [m[2] for r in results for m in r.matched if kind == "all" or m[0] == kind]
        out[kind] = {
            "labelled": int((tp + fn).sum()),
            "raised": int((tp + fp).sum()),
            "true_positives": int(tp.sum()),
            "false_alerts": int(fp.sum()),
            "missed": int(fn.sum()),
            "precision": estimate(tp, tp + fp),
            "recall": estimate(tp, tp + fn),
            "false_alerts_per_hour": estimate(fp, hours),
            "seconds_from_label_start_to_alert": {
                "median": float(np.median(delays)) if delays else None,
                "p90": float(np.percentile(delays, 90)) if delays else None,
            },
        }
    return out


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--scenarios", type=Path, metavar="FIXTURE_FRAMES_DIR")
    parser.add_argument("--cost", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--process-fps", type=float, default=2.0)
    parser.add_argument("--tolerance", type=float, default=5.0)
    parser.add_argument("--threads", type=int, default=2, help="torch threads (platform default 2)")
    parser.add_argument("--resamples", type=int, default=1000)
    parser.add_argument("--cache-dir", type=Path, default=faces.default_cache_dir())
    parser.add_argument("--exclusive-seats", action="store_true")
    parser.add_argument("--clear-after", type=float, default=None)
    parser.add_argument("--min-track-hits", type=int, default=1)
    parser.add_argument("--min-person-size", type=float, default=0.0)
    parser.add_argument("--min-phone-size", type=float, default=0.0)
    parser.add_argument("--object-interval", type=int, default=1)
    args = parser.parse_args()

    import torch

    torch.set_num_threads(args.threads)
    detector = MtcnnFaceDetector()
    weights = HERE.parents[1] / "backend" / "yolo11n.pt"
    objects = YoloObjectDetector(
        weights if weights.is_file() else "yolo11n.pt",
        min_person_size=args.min_person_size,
        min_phone_size=args.min_phone_size,
    )
    options = proctoring.Options(
        exclusive_seats=args.exclusive_seats,
        clear_after=args.clear_after,
        min_track_hits=args.min_track_hits,
        object_interval=args.object_interval,
    )
    result: dict[str, object] = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "settings": {
            "process_fps": args.process_fps,
            "tolerance_seconds": args.tolerance,
            "durations": dataclasses.asdict(Durations()),
            "options": dataclasses.asdict(options),
            "min_person_size": args.min_person_size,
            "min_phone_size": args.min_phone_size,
        },
    }

    manifest = args.manifest
    if args.scenarios:
        manifest = scenarios.build(args.scenarios, args.cache_dir / "scenarios")
        result["note"] = (
            "LIMITED: scripted fixture stills repeated at 2 fps; checks the platform's timing rules, "
            "not detector accuracy"
        )
        result["scenarios"] = {name: what for name, (what, _, _) in scenarios.SCENARIOS.items()}
    if manifest:
        clips = proctoring.load_manifest(manifest)
        raw = json.loads(manifest.read_text(encoding="utf-8"))["clips"]

        def face_boxes(image):  # type: ignore[no-untyped-def]
            return [face.box for face in detector.detect(image)]

        def scene(image):  # type: ignore[no-untyped-def]
            found = objects.detect(image)
            return [(d.box, d.confidence) for d in found.people], [
                (d.box, d.confidence) for d in found.phones
            ]

        by_split: dict[str, tuple[list[proctoring.ClipResult], list[str]]] = {}
        per_clip = []
        for clip, entry in zip(clips, raw, strict=True):
            outcome = proctoring.run_clip(
                clip,
                face_boxes=face_boxes,
                scene=scene,
                durations=Durations(),
                process_fps=args.process_fps,
                options=options,
            )
            scored = proctoring.score(outcome, clip.labels, tolerance=args.tolerance)
            split = entry.get("split", "test")
            participant = str(entry.get("participant", clip.name))
            by_split.setdefault(split, ([], []))[0].append(scored)
            by_split[split][1].append(participant)
            per_clip.append(
                {
                    "clip": entry.get("frames") or entry.get("video"),
                    "split": split,
                    "seats": scored.seats,
                    "raised": [dataclasses.asdict(e) for e in scored.raised],
                    "false_alerts": [dataclasses.asdict(e) for e in scored.false_alerts],
                    "missed": [dataclasses.asdict(m) for m in scored.missed],
                }
            )
        result["splits"] = {
            split: split_summary(items, people, args.resamples) for split, (items, people) in by_split.items()
        }
        result["per_clip"] = per_clip

    if args.cost:
        from harness import frame_cost

        from mrsad_ml import FaceEmbedder
        from mrsad_ml import stack_faces as stack

        embedder = FaceEmbedder.stock_vggface2(torch_threads=args.threads)
        result["cost"] = frame_cost.measure(
            detect=detector.detect,
            embed=lambda _frame, found: embedder.embed(stack(found)),
            objects=objects.detect,
            threads=args.threads,
        )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
