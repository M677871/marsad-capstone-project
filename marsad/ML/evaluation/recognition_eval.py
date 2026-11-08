"""Recognition evaluation with a held-out TEST set and confidence intervals (docs/ML_PIPELINE.md,
Part 2). Every recognition change is tuned on DEV and judged on TEST with this script.

    cd marsad/ML
    python evaluation/recognition_eval.py --out <file.json>                       # baseline, both splits
    python evaluation/recognition_eval.py --policies baseline,<name> --splits dev --out <file.json>
    python evaluation/recognition_eval.py --cost --out <file.json>          # + per-frame cost and memory

The data is the recognition benchmark's fixed LFW set (4,989 images: 610 people with at least four
photos, capped at ten, and 1,000 one-photo strangers), split by person into DEV and TEST
(`harness/splits.py`): tune on DEV, report on TEST, never the other way round.

Per split and policy:

* **verification**, all pairs inside the split: TAR at FAR 0.1% and 1%, the EER;
* **identification** on simulated rosters (30 students, and a large class of 120), enrolled by the
  platform's rule and decided by `mrsad_ml.decide`: genuine faces accepted as the right student,
  as the wrong one, sent to review, rejected; rank-1; unknown faces accepted or sent to review;
* **K-of-T sessions** with the platform's `AttendanceTracker` (3 in 10 s), at the legacy 5 fps
  and at the live page's real rate (`--live-fps`): students marked, time to mark, wrong marks,
  outsiders who got somebody marked;
* **conditions**: the same rosters with each query photo transformed (`harness/conditions.py`:
  dim, dark, blur, motion, small, masked; synthetic) and by natural pose;
* every rate with a 95% identity-cluster bootstrap interval, and every policy against `baseline`
  as a paired difference on the same queries.

Detection and vectors are cached outside the repository (`--cache-dir`). Nothing is trained and
no image is written anywhere. Two runs with the same arguments give the same file, apart from
`generated_at`, `seconds` and the cost block (timings).
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from harness import bootstrap, conditions, faces, lfw, policies, preps, splits  # noqa: E402
from harness.rosters import (
    GENUINE,
    UNKNOWN,
    Decided,
    Policy,
    check_against_reference,
    decide_rosters,
    make_rosters,
)  # noqa: E402
from harness.sessions import SessionRecords, run_sessions  # noqa: E402

from mrsad_ml import FaceEmbedder, MtcnnFaceDetector  # noqa: E402
from mrsad_ml import stack_faces as stack  # noqa: E402
from mrsad_ml.evaluation import metrics  # noqa: E402

#: The platform's settings (backend/app/core/config defaults; backend/.env sets no ML variable).
CONFIRM_K, CONFIRM_WINDOW = 3, 10.0
ENROLL_PHOTOS, ENROLL_CONSISTENCY = 3, 0.60
#: How many of each enrolled person's query photos the condition runs transform.
CONDITION_QUERIES = 3


def genuine_rates(decided: Decided) -> dict[str, np.ndarray]:
    mask = decided.mask("genuine")
    outcome = decided.outcome[mask]
    code = {name: i for i, name in enumerate(GENUINE)}
    return {
        "accept_correct": outcome == code["accept_correct"],
        "accept_wrong": outcome == code["accept_wrong"],
        "review": (outcome == code["review_correct"]) | (outcome == code["review_wrong"]),
        "reject": outcome == code["reject"],
        "no_face": outcome == code["no_face"],
        "rank1": decided.rank1[mask],
    }


def unknown_rates(decided: Decided) -> dict[str, np.ndarray]:
    mask = decided.mask("unknown")
    outcome = decided.outcome[mask]
    code = {name: i for i, name in enumerate(UNKNOWN)}
    return {
        "accept": outcome == code["accept"],
        "review": outcome == code["review"],
        "reject": outcome == code["reject"],
        "no_face": outcome == code["no_face"],
    }


def clusters_of(decided: Decided, kind: str) -> list[str]:
    mask = decided.mask(kind)
    return [name for name, keep in zip(decided.cluster, mask, strict=True) if keep]


def identification_block(decided: Decided, resamples: int) -> dict[str, object]:
    out: dict[str, object] = {}
    g_clusters, u_clusters = clusters_of(decided, "genuine"), clusters_of(decided, "unknown")
    for name, hits in genuine_rates(decided).items():
        out[f"genuine_{name}"] = bootstrap.rate(g_clusters, hits, resamples=resamples).as_dict()
    for name, hits in unknown_rates(decided).items():
        out[f"unknown_{name}"] = bootstrap.rate(u_clusters, hits, resamples=resamples).as_dict()
    out["counts"] = {
        "genuine": {n: int(v.sum()) for n, v in genuine_rates(decided).items()},
        "unknown": {n: int(v.sum()) for n, v in unknown_rates(decided).items()},
    }
    return out


def paired_block(base: Decided, other: Decided, resamples: int) -> dict[str, object]:
    """other minus base, per metric, on the same queries."""
    out: dict[str, object] = {}
    g_clusters, u_clusters = clusters_of(base, "genuine"), clusters_of(base, "unknown")
    gb, go = genuine_rates(base), genuine_rates(other)
    ub, uo = unknown_rates(base), unknown_rates(other)
    for name in gb:
        out[f"genuine_{name}"] = bootstrap.paired(
            g_clusters, gb[name], go[name], resamples=resamples
        ).as_dict()
    for name in ub:
        out[f"unknown_{name}"] = bootstrap.paired(
            u_clusters, ub[name], uo[name], resamples=resamples
        ).as_dict()
    return out


def session_block(records: SessionRecords, resamples: int) -> dict[str, object]:
    students = records.kind == 0
    outsiders = records.kind == 1
    s_clusters = [c for c, k in zip(records.cluster, students, strict=True) if k]
    o_clusters = [c for c, k in zip(records.cluster, outsiders, strict=True) if k]
    times = records.seconds[students & records.correct]
    return {
        "students": int(students.sum()),
        "marked_correctly": bootstrap.rate(
            s_clusters, records.correct[students], resamples=resamples
        ).as_dict(),
        "marked_as_someone_else": bootstrap.rate(
            s_clusters, records.wrong[students], resamples=resamples
        ).as_dict(),
        "not_marked": bootstrap.rate(s_clusters, ~records.marked[students], resamples=resamples).as_dict(),
        "seconds_to_mark_median": float(np.median(times)) if times.size else None,
        "seconds_to_mark_p95": float(np.percentile(times, 95)) if times.size else None,
        "outsiders": int(outsiders.sum()),
        "outsiders_marked": bootstrap.rate(
            o_clusters, records.marked[outsiders], resamples=resamples
        ).as_dict(),
        "counts": {
            "marked_correctly": int(records.correct[students].sum()),
            "marked_as_someone_else": int(records.wrong[students].sum()),
            "not_marked": int((~records.marked[students]).sum()),
            "outsiders_marked": int(records.marked[outsiders].sum()),
        },
    }


def session_paired(base: SessionRecords, other: SessionRecords, resamples: int) -> dict[str, object]:
    students = base.kind == 0
    outsiders = base.kind == 1
    s_clusters = [c for c, k in zip(base.cluster, students, strict=True) if k]
    o_clusters = [c for c, k in zip(base.cluster, outsiders, strict=True) if k]
    return {
        "marked_correctly": bootstrap.paired(
            s_clusters, base.correct[students], other.correct[students], resamples=resamples
        ).as_dict(),
        "marked_as_someone_else": bootstrap.paired(
            s_clusters, base.wrong[students], other.wrong[students], resamples=resamples
        ).as_dict(),
        "not_marked": bootstrap.paired(
            s_clusters, ~base.marked[students], ~other.marked[students], resamples=resamples
        ).as_dict(),
        "outsiders_marked": bootstrap.paired(
            o_clusters, base.marked[outsiders], other.marked[outsiders], resamples=resamples
        ).as_dict(),
    }


def pose_block(decided: Decided, bucket_of: dict[int, str | None], resamples: int) -> dict[str, object]:
    """Genuine and unknown outcomes by the query photo's natural pose (clean photos)."""
    out: dict[str, object] = {}
    g_mask = decided.mask("genuine")
    u_mask = decided.mask("unknown")
    g_rates, u_rates = genuine_rates(decided), unknown_rates(decided)
    g_images, u_images = decided.image[g_mask], decided.image[u_mask]
    g_clusters, u_clusters = clusters_of(decided, "genuine"), clusters_of(decided, "unknown")
    for bucket, _, _ in conditions.POSE_BUCKETS:
        g_sel = np.asarray([bucket_of.get(int(i)) == bucket for i in g_images])
        u_sel = np.asarray([bucket_of.get(int(i)) == bucket for i in u_images])
        row: dict[str, object] = {"genuine_queries": int(g_sel.sum()), "unknown_queries": int(u_sel.sum())}
        if g_sel.any():
            gc = [c for c, k in zip(g_clusters, g_sel, strict=True) if k]
            for name in ("accept_correct", "accept_wrong", "review", "reject"):
                row[f"genuine_{name}"] = bootstrap.rate(
                    gc, g_rates[name][g_sel], resamples=resamples
                ).as_dict()
        if u_sel.any():
            uc = [c for c, k in zip(u_clusters, u_sel, strict=True) if k]
            for name in ("accept", "review"):
                row[f"unknown_{name}"] = bootstrap.rate(
                    uc, u_rates[name][u_sel], resamples=resamples
                ).as_dict()
        out[bucket] = row
    return out


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--policies", default="baseline")
    parser.add_argument("--splits", default="dev,test")
    parser.add_argument("--conditions", default="all", help="'all', 'none', or a comma list")
    parser.add_argument("--cache-dir", type=Path, default=faces.default_cache_dir())
    parser.add_argument("--threads", type=int, default=4, help="torch threads for the bulk run")
    parser.add_argument("--resamples", type=int, default=1000)
    parser.add_argument("--rosters", type=int, default=400)
    parser.add_argument("--roster-size", type=int, default=30)
    parser.add_argument("--large-rosters", type=int, default=50)
    parser.add_argument("--large-roster-size", type=int, default=120)
    parser.add_argument("--session-rosters", type=int, default=100)
    parser.add_argument("--live-fps", type=float, default=1.5, help="the live page's measured frame rate")
    parser.add_argument("--cost", action="store_true", help="also time each stage per frame, and memory")
    parser.add_argument("--cost-only", action="store_true", help="only the per-frame cost and memory")
    parser.add_argument("--cost-threads", type=int, default=2, help="the platform's INFERENCE_TORCH_THREADS")
    parser.add_argument("--smoke", action="store_true", help="a tiny subset, to check the script runs")
    parser.add_argument(
        "--condition-split",
        default=None,
        help="transform only this split's photos (exploration on DEV; TEST runs leave it unset)",
    )
    args = parser.parse_args()

    started = time.monotonic()
    torch.set_num_threads(args.threads)
    evalset = lfw.build(folders_limit=900, strangers=60) if args.smoke else lfw.build()
    if args.smoke:
        args.rosters, args.roster_size, args.large_rosters, args.large_roster_size = 12, 6, 3, 10
        args.session_rosters, args.resamples = 4, 100
    detector = MtcnnFaceDetector()
    embedder = FaceEmbedder.stock_vggface2(torch_threads=args.threads)
    found = faces.detections(evalset, detector, args.cache_dir, label="detect")
    vectors, mask = faces.embeddings(
        evalset,
        found,
        faces.platform_crop(detector),
        embedder.embed,
        args.cache_dir,
        variant="baseline",
        model_version=embedder.info.model_version,
        label="baseline",
    )
    gallery = metrics.build_gallery(
        vectors,
        mask,
        evalset.identities,
        evalset.enrollable,
        [row.single for row in found],
        photos=ENROLL_PHOTOS,
        consistency=ENROLL_CONSISTENCY,
    )
    photos_of: dict[str, list[int]] = {}
    for index, name in enumerate(evalset.identities):
        if mask[index]:
            photos_of.setdefault(name, []).append(index)
    pose_of = {index: conditions.pose_bucket(row) for index, row in enumerate(found)}

    chosen_policies: list[Policy] = [policies.get(name) for name in args.policies.split(",")]
    if chosen_policies[0].name != "baseline":
        chosen_policies.insert(0, policies.get("baseline"))
    condition_names = (
        list(conditions.CONDITIONS)
        if args.conditions == "all"
        else []
        if args.conditions == "none"
        else args.conditions.split(",")
    )

    # The condition query set: each enrolled person's first CONDITION_QUERIES query photos, and
    # every stranger with a face, on both splits (so DEV and TEST share one cache).
    strangers_all = [i for i, person in enumerate(evalset.enrollable) if not person and mask[i]]
    condition_indices = sorted(
        {int(q) for s in gallery.enrolled for q in s.queries[:CONDITION_QUERIES]} | set(strangers_all)
    )
    # One set per live query pipeline the policies use: (frame preparation, live minimum face box);
    # (None, None) is the frame as it came through the platform's detector.
    if args.condition_split:
        only = set(splits.members(evalset.identities, args.condition_split))
        condition_indices = [i for i in condition_indices if i in only]
    condition_faces: dict[tuple[str | None, float | None], dict[str, conditions.ConditionFaces]] = {}
    if condition_names and not args.cost_only:
        for key in dict.fromkeys((p.prep, p.live_min_face) for p in chosen_policies):
            prep_name, live_min_face = key
            prepare = preps.get(prep_name) if prep_name else None
            live_detector = detector
            if live_min_face is not None:
                # The same network and image pyramid; only the box filter keeps smaller faces.
                live_detector = MtcnnFaceDetector()
                live_detector.min_face_size = live_min_face  # type: ignore[assignment]
            tag = "+".join(t for t in (prep_name, f"keep{live_min_face:g}" if live_min_face else None) if t)
            condition_faces[key] = {
                name: conditions.condition_faces(
                    name,
                    evalset,
                    condition_indices,
                    found,
                    live_detector,
                    embedder,
                    args.cache_dir,
                    prepare=prepare,
                    prepare_tag=tag,
                )
                for name in ["clean", *condition_names]
            }

    result: dict[str, object] = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "eval_set": {"fingerprint": evalset.fingerprint, "images": len(evalset)},
        "model_version": embedder.info.model_version,
        "settings": {
            "confirm_k": CONFIRM_K,
            "confirm_window_seconds": CONFIRM_WINDOW,
            "enroll_photos": ENROLL_PHOTOS,
            "enroll_consistency": ENROLL_CONSISTENCY,
            "rosters": [args.roster_size, args.rosters],
            "large_rosters": [args.large_roster_size, args.large_rosters],
            "session_rosters": args.session_rosters,
            "live_fps": args.live_fps,
            "resamples": args.resamples,
            "condition_queries_per_person": CONDITION_QUERIES,
        },
        "policies": {
            p.name: {
                "combine": p.combine,
                "accept": p.accept,
                "review": p.review,
                "margin": p.margin,
                "gates": [getattr(g, "__name__", repr(g)) for g in p.gates],
                "prep": p.prep,
                "live_min_face": p.live_min_face,
                "keep_face": getattr(p.keep_face, "__name__", None),
                "note": p.note,
            }
            for p in chosen_policies
        },
        "conditions": {name: conditions.CONDITIONS[name][0] for name in condition_names},
        "condition_detection": {
            ("+".join(str(k) for k in key if k is not None) or "as_captured"): {
                name: {"images": int(cf.found.size), "subject_found": int(cf.found.sum())}
                for name, cf in faces_by_name.items()
            }
            for key, faces_by_name in condition_faces.items()
        },
        "splits": {},
    }

    for split in [] if args.cost_only else args.splits.split(","):
        members = set(splits.members(evalset.identities, split))
        students = [s for s in gallery.enrolled if s.enrollment[0] in members]
        strangers = [i for i in strangers_all if i in members]
        print(f"[{split}] {len(students)} enrolled people, {len(strangers)} strangers", file=sys.stderr)
        small = make_rosters(
            students,
            strangers,
            evalset.identities,
            split=split,
            size=args.roster_size,
            count=args.rosters,
            unknown_per_roster=60,
            seed=2026,
        )
        large = make_rosters(
            students,
            strangers,
            evalset.identities,
            split=split,
            size=args.large_roster_size,
            count=args.large_rosters,
            unknown_per_roster=200,
            seed=2027,
        )
        split_out: dict[str, object] = {
            "people_with_4_photos": len({evalset.identities[i] for i in members if evalset.enrollable[i]}),
            "enrolled": len(students),
            "strangers": len(strangers),
            "images": len(members),
            "reference_check": check_against_reference(small, vectors, combine="max"),
        }
        # Verification: every pair of this split's images with a face.
        rows = np.asarray(sorted(i for i in members if mask[i]))
        names = [evalset.identities[i] for i in rows]
        person_ids = {name: k for k, name in enumerate(dict.fromkeys(names))}
        pairs = bootstrap.pair_set(
            vectors[rows],
            np.asarray([person_ids[n] for n in names]),
            np.asarray([evalset.enrollable[i] for i in rows]),
        )
        split_out["verification"] = bootstrap.verification(pairs, resamples=200 if not args.smoke else 20)

        base_small = base_large = None
        base_sessions: dict[str, SessionRecords] = {}
        base_conditions: dict[str, Decided] = {}
        per_policy: dict[str, object] = {}
        for policy in chosen_policies:
            block: dict[str, object] = {}
            d_small = decide_rosters(policy, small, vectors, vectors, mask)
            d_large = decide_rosters(policy, large, vectors, vectors, mask)
            block["identification"] = {
                f"roster{args.roster_size}": identification_block(d_small, args.resamples),
                f"roster{args.large_roster_size}": identification_block(d_large, args.resamples),
            }
            block["pose"] = pose_block(d_small, pose_of, args.resamples)
            sessions_out: dict[str, object] = {}
            policy_sessions: dict[str, SessionRecords] = {}
            for label, fps in (("fps5", 5.0), ("fps_live", args.live_fps)):
                records = run_sessions(
                    policy,
                    small,
                    vectors,
                    mask,
                    photos_of,
                    confirm_k=CONFIRM_K,
                    window_seconds=CONFIRM_WINDOW,
                    fps=fps,
                    roster_limit=args.session_rosters,
                )
                policy_sessions[label] = records
                sessions_out[label] = {"fps": fps, **session_block(records, args.resamples)}
            block["sessions"] = sessions_out
            cond_out: dict[str, object] = {}
            policy_conditions: dict[str, Decided] = {}
            for name, cf in condition_faces.get((policy.prep, policy.live_min_face), {}).items():
                q_vectors = np.zeros_like(vectors)
                q_found = np.zeros(len(evalset), dtype=bool)
                q_vectors[cf.indices] = cf.vectors
                kept = cf.found.copy()
                if policy.keep_face is not None:
                    kept &= np.asarray([bool(policy.keep_face(row)) for row in cf.quality])
                q_found[cf.indices] = kept
                decided = decide_rosters(
                    policy,
                    small,
                    vectors,
                    q_vectors,
                    q_found,
                    genuine_filter=lambda s: s.queries[:CONDITION_QUERIES],
                )
                policy_conditions[name] = decided
                in_split = np.asarray([int(i) in members for i in cf.indices])
                row = identification_block(decided, args.resamples)
                row["subject_found"] = round(float(cf.found[in_split].mean()), 6) if in_split.any() else None
                if name != "clean":
                    row["vs_clean"] = paired_block(policy_conditions["clean"], decided, args.resamples)
                cond_out[name] = row
            block["conditions"] = cond_out
            if policy.name == "baseline":
                base_small, base_large = d_small, d_large
                base_sessions, base_conditions = policy_sessions, policy_conditions
            else:
                assert base_small is not None and base_large is not None
                block["vs_baseline"] = {
                    f"roster{args.roster_size}": paired_block(base_small, d_small, args.resamples),
                    f"roster{args.large_roster_size}": paired_block(base_large, d_large, args.resamples),
                    "sessions": {
                        label: session_paired(base_sessions[label], policy_sessions[label], args.resamples)
                        for label in policy_sessions
                    },
                    "conditions": {
                        name: paired_block(base_conditions[name], policy_conditions[name], args.resamples)
                        for name in policy_conditions
                    },
                }
            per_policy[policy.name] = block
            print(
                f"[{split}] {policy.name} done ({time.monotonic() - started:.0f} s)",
                file=sys.stderr,
                flush=True,
            )
        split_out["policies"] = per_policy
        result["splits"][split] = split_out  # type: ignore[index]

    if args.cost or args.cost_only:
        from harness import frame_cost

        objects = None
        try:
            from mrsad_ml import YoloObjectDetector

            weights = HERE.parents[1] / "backend" / "yolo11n.pt"
            yolo = YoloObjectDetector(weights if weights.is_file() else "yolo11n.pt")
            objects = yolo.detect
        except Exception as exc:  # noqa: BLE001 - YOLO is optional for the recognition numbers
            print(f"YOLO unavailable, cost without it: {exc}", file=sys.stderr)
        result["cost"] = frame_cost.measure(
            detect=detector.detect,
            embed=lambda _frame, found_faces: embedder.embed(stack(found_faces)),
            objects=objects,
            threads=args.cost_threads,
        )

    result["seconds"] = round(time.monotonic() - started, 1)
    result["environment"] = {"python": platform.python_version(), "machine": platform.processor()}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
