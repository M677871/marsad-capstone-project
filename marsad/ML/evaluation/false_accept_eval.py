"""False-accept protocol (2026-11-05): how often does somebody who is NOT in the class get a
student marked present, and what does each fix cost the students who are?

    cd marsad/ML
    python evaluation/false_accept_eval.py --splits dev --out <file.json>            # tune on DEV
    python evaluation/false_accept_eval.py --splits test --policies agree,agree+level:0.62 --out <file.json>

The failure that started it: a live session's camera, pointed at a wall with a painting, marked an
absent student present ("AI · unreviewed", confidence 0.54). Everything here runs the platform's
own decision (`mrsad_ml.decide`, `require_agreement`, `AttendanceTracker`) on the recognition
benchmark's LFW set, split by person into DEV (tuning) and TEST (reported once):

* **per face**, against rosters of 20, 40 and 80 students: unknown faces auto-marked (the false
  accept rate per frame), sent to review, and genuine faces accepted as the right student (TAR),
  as the wrong one, sent to review; an operating curve over the auto-mark level;
* **per session**, with the platform's K-of-T (3 in 10 s) at the live page's rate (1.85 frames a
  second): every roster student but a fifth (absent) sits for 60 s showing their photos, one
  outsider who moves (a non-roster person's photos), and one static outsider (a stranger's photo
  in jittered frames: `harness/jitter.py`); wrong marks per session counts every student marked as
  someone else and every outsider who got a student marked. Still students (jittered frames of
  one photo) are run too: the case a stricter rule costs most;
* **scenes** (`harness/scenes.py`): wall, painting, poster, screen, partial, small, blurry, each
  around a stranger, decided against rosters of 40 as a static stream;
* **synthetic** (`harness/synthetic.py`): look-alikes at a set similarity, and hub enrollments;
  plus natural hubness: does a student whose photos resemble everybody attract the false accepts?
* **domain** (`--domain`): every photo, enrollment and query alike, seen through one low-grade
  camera (`harness/domains.py`): do impostor scores rise?

Policies are harness specs (`harness/policies.py`): `agree` is the platform today (max, accept
0.47, review 0.39, margin 0.05, two-photo agreement on); `agree+level:L` adds an auto-mark level L
(an accept scoring below L is shown to the instructor instead of marked); `agree+level:L:agree`
reads the two-best-photo mean instead of the best photo. Intervals are 95% identity-cluster
bootstrap (sessions: resampled by session). Nothing is trained; no image is written anywhere.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from harness import bootstrap, domains, faces, jitter, lfw, policies, scenes, splits, synthetic  # noqa: E402
from harness.face_scores import check_against_platform, decide_arrays, face_scores  # noqa: E402
from harness.rosters import Policy, RosterSet, decide_faces, enrollment_block, make_rosters  # noqa: E402
from harness.sessions import START, _sit  # noqa: E402

from mrsad_ml import AttendanceTracker, FaceEmbedder, MatchDecision, MtcnnFaceDetector  # noqa: E402
from mrsad_ml.evaluation import metrics  # noqa: E402

#: The platform's settings (backend/app/core/config defaults).
ACCEPT, REVIEW, MARGIN = 0.47, 0.39, 0.05
CONFIRM_K, CONFIRM_WINDOW = 3, 10.0
ENROLL_PHOTOS, ENROLL_CONSISTENCY = 3, 0.60
#: The live page's rate for one face: 1 / (0.4 s wait after each ack + ~0.14 s per frame).
LIVE_FPS = 1.85
PLATFORM = "agree"


def rate(clusters: list[str], hits: np.ndarray, resamples: int) -> dict[str, object]:
    return bootstrap.rate(clusters, hits, resamples=resamples).as_dict()


def per_face(fs, level: float | None, on: str) -> dict[str, np.ndarray]:
    accepted, reviewed = decide_arrays(
        fs.s1, fs.s2, fs.agree, accept=ACCEPT, review=REVIEW, margin=MARGIN, agreement=True, level=level, level_on=on
    )
    genuine = fs.mask("genuine")
    return {
        "genuine": genuine,
        "unknown_auto_marked": accepted & ~genuine,
        "unknown_suggested": reviewed & ~genuine,
        "genuine_accepted_right": accepted & genuine & fs.correct,
        "genuine_accepted_wrong": accepted & genuine & ~fs.correct,
        "genuine_suggested": reviewed & genuine,
    }


def parse_level(spec: str) -> tuple[float | None, str]:
    """`agree` -> (None, s1); `agree+level:0.62[:agree]` -> (0.62, s1|agree)."""
    for part in spec.split("+"):
        if part.startswith("level:"):
            values = part.removeprefix("level:").split(":")
            return float(values[0]), values[1] if len(values) > 1 else "s1"
    return None, "s1"


def face_block(fs, names: list[str], resamples: int) -> dict[str, object]:
    out: dict[str, object] = {}
    genuine = fs.mask("genuine")
    g_clusters = [c for c, k in zip(fs.cluster, genuine, strict=True) if k]
    u_clusters = [c for c, k in zip(fs.cluster, genuine, strict=True) if not k]
    base = per_face(fs, *parse_level(PLATFORM))
    for name in names:
        rows = per_face(fs, *parse_level(name))
        block: dict[str, object] = {}
        for metric in ("unknown_auto_marked", "unknown_suggested"):
            block[metric] = rate(u_clusters, rows[metric][~genuine], resamples)
            if name != PLATFORM:
                block[f"{metric}_vs_platform"] = bootstrap.paired(
                    u_clusters, base[metric][~genuine], rows[metric][~genuine], resamples=resamples
                ).as_dict()
        for metric in ("genuine_accepted_right", "genuine_accepted_wrong", "genuine_suggested"):
            block[metric] = rate(g_clusters, rows[metric][genuine], resamples)
            if name != PLATFORM:
                block[f"{metric}_vs_platform"] = bootstrap.paired(
                    g_clusters, base[metric][genuine], rows[metric][genuine], resamples=resamples
                ).as_dict()
        block["counts"] = {"genuine_faces": int(genuine.sum()), "unknown_faces": int((~genuine).sum())}
        out[name] = block
    return out


def sweep(fs, levels: np.ndarray) -> dict[str, object]:
    """The operating curve over the auto-mark level, no intervals (DEV tuning)."""
    genuine = fs.mask("genuine")
    out: dict[str, object] = {}
    for on in ("s1", "agree"):
        rows = []
        for level in levels:
            r = per_face(fs, float(level), on)
            rows.append(
                {
                    "level": round(float(level), 3),
                    "unknown_auto_marked": float(r["unknown_auto_marked"][~genuine].mean()),
                    "unknown_suggested": float(r["unknown_suggested"][~genuine].mean()),
                    "genuine_accepted_right": float(r["genuine_accepted_right"][genuine].mean()),
                    "genuine_accepted_wrong": float(r["genuine_accepted_wrong"][genuine].mean()),
                    "genuine_suggested": float(r["genuine_suggested"][genuine].mean()),
                }
            )
        out[on] = rows
    base = per_face(fs, None, "s1")
    out["platform"] = {
        "unknown_auto_marked": float(base["unknown_auto_marked"][~genuine].mean()),
        "genuine_accepted_right": float(base["genuine_accepted_right"][genuine].mean()),
    }
    # The impostor score distribution behind it: each unknown face's best roster score.
    out["unknown_best_score_percentiles"] = {
        str(p): round(float(np.percentile(fs.s1[~genuine], p)), 4) for p in (50, 90, 95, 99, 99.5, 99.9)
    }
    out["genuine_best_score_percentiles"] = {
        str(p): round(float(np.percentile(fs.s1[genuine & fs.correct], p)), 4) for p in (0.5, 1, 2, 5, 10, 50)
    }
    return out


def _sit_static(decisions: list[MatchDecision | None], policy: Policy, frames: int, fps: float) -> tuple[float, MatchDecision | None]:
    """A still face: the same few jittered frames, over and over, through the platform's tracker."""
    tracker = AttendanceTracker(policy.thresholds, confirm_k=CONFIRM_K, window_seconds=CONFIRM_WINDOW)
    if not any(d is not None for d in decisions):
        return float("nan"), None
    for frame in range(frames):
        decision = decisions[frame % len(decisions)]
        if decision is None:
            continue
        sighting = tracker.observe_decision(decision, now=START + timedelta(seconds=frame / fps))
        if sighting.outcome == "marked":
            return frame / fps, decision
    return float("nan"), None


def sessions_block(
    policy: Policy,
    rosters: RosterSet,
    vectors: np.ndarray,
    mask: np.ndarray,
    photos_of: dict[str, list[int]],
    stranger_jitter: dict[int, tuple[np.ndarray, np.ndarray]],
    student_jitter: dict[int, tuple[np.ndarray, np.ndarray]],
    *,
    seconds: float,
    fps: float,
    roster_limit: int,
    resamples: int,
    absent_share: float = 0.2,
    seed: int = 2026,
) -> dict[str, object]:
    frames = int(seconds * fps)
    sitting = {"policy": policy, "frames": frames, "fps": fps, "confirm_k": CONFIRM_K, "window_seconds": CONFIRM_WINDOW}
    students_rows: dict[str, list] = {"cluster": [], "right": [], "wrong": [], "absent_identity": [], "seconds": []}
    still_rows: dict[str, list] = {"cluster": [], "right": [], "wrong": [], "seconds": []}
    moving: dict[str, list] = {"cluster": [], "marked": []}
    static: dict[str, list] = {"cluster": [], "marked": [], "score": []}
    per_session: list[int] = []
    for r in range(min(roster_limit, len(rosters.rosters))):
        students = [rosters.students[p] for p in rosters.rosters[r]]
        ids = [s.student_id for s in students]
        block = enrollment_block(vectors, students)
        rng = np.random.default_rng([seed, r])
        present = rng.random(len(students)) >= absent_share
        absent_ids = {ids[i] for i in range(len(students)) if not present[i]}
        names = [rosters.identities[int(i)] for i in rosters.unknown[r]]
        mover = next((n for n in names if len(photos_of.get(n, [])) >= 2), None)
        still = next((int(i) for i in rosters.unknown[r] if int(i) in stranger_jitter and stranger_jitter[int(i)][1].any()), None)
        wanted = sorted({int(q) for s, here in zip(students, present, strict=True) if here for q in s.queries} | set(photos_of.get(mover, []) if mover else []))
        usable = [i for i in wanted if mask[i]]
        decided: dict[int, MatchDecision] = {}
        if usable:
            decisions, _ = decide_faces(policy, block, ids, vectors[usable])
            decided = dict(zip(usable, decisions, strict=True))
        wrong_here = 0
        for position, student in enumerate(students):
            if not present[position]:
                continue
            at, decision = _sit(student.queries, decided, np.random.default_rng([seed, r, position]), **sitting)
            hit = decision is not None
            right = hit and decision.student_id == ids[position]  # type: ignore[union-attr]
            wrong = hit and not right
            wrong_here += int(wrong)
            students_rows["cluster"].append(student.name)
            students_rows["right"].append(right)
            students_rows["wrong"].append(wrong)
            students_rows["absent_identity"].append(wrong and decision.student_id in absent_ids)  # type: ignore[union-attr]
            students_rows["seconds"].append(at)
            # The same student sitting still: one photo, jittered frames.
            first = int(student.queries[0])
            if first in student_jitter:
                vec, ok = student_jitter[first]
                if ok.any():
                    ds, _ = decide_faces(policy, block, ids, vec[ok])
                    seq: list[MatchDecision | None] = []
                    it = iter(ds)
                    for flag in ok:
                        seq.append(next(it) if flag else None)
                    at_s, d_s = _sit_static(seq, policy, frames, fps)
                    still_rows["cluster"].append(student.name)
                    still_rows["right"].append(d_s is not None and d_s.student_id == ids[position])
                    still_rows["wrong"].append(d_s is not None and d_s.student_id != ids[position])
                    still_rows["seconds"].append(at_s)
        if mover is not None:
            _, decision = _sit(photos_of[mover], decided, np.random.default_rng([seed, r, 1000]), **sitting)
            moving["cluster"].append(mover)
            moving["marked"].append(decision is not None)
            wrong_here += int(decision is not None)
        if still is not None:
            vec, ok = stranger_jitter[still]
            ds, _ = decide_faces(policy, block, ids, vec[ok])
            seq = []
            it = iter(ds)
            for flag in ok:
                seq.append(next(it) if flag else None)
            _, decision = _sit_static(seq, policy, frames, fps)
            static["cluster"].append(rosters.identities[still])
            static["marked"].append(decision is not None)
            static["score"].append(max(d.similarity for d in ds))
            wrong_here += int(decision is not None)
        per_session.append(wrong_here)

    def arr(values: list) -> np.ndarray:
        return np.asarray(values, dtype=bool)

    seconds_marked = np.asarray(students_rows["seconds"], dtype=np.float64)
    still_seconds = np.asarray(still_rows["seconds"], dtype=np.float64)
    sessions = np.asarray(per_session, dtype=np.float64)
    session_ids = [str(i) for i in range(len(per_session))]
    return {
        "sessions": len(per_session),
        "students_marked_right": rate(students_rows["cluster"], arr(students_rows["right"]), resamples),
        "students_marked_wrong": rate(students_rows["cluster"], arr(students_rows["wrong"]), resamples),
        "students_marked_as_an_absent_student": int(sum(students_rows["absent_identity"])),
        "median_seconds_to_mark": round(float(np.nanmedian(seconds_marked)), 2) if np.isfinite(seconds_marked).any() else None,
        "still_students_marked_right": rate(still_rows["cluster"], arr(still_rows["right"]), resamples),
        "still_students_marked_wrong": rate(still_rows["cluster"], arr(still_rows["wrong"]), resamples),
        "still_median_seconds_to_mark": round(float(np.nanmedian(still_seconds)), 2) if np.isfinite(still_seconds).any() else None,
        "moving_outsider_got_a_student_marked": rate(moving["cluster"], arr(moving["marked"]), resamples),
        "static_outsider_got_a_student_marked": rate(static["cluster"], arr(static["marked"]), resamples),
        "wrong_marks_per_session": bootstrap.rate(session_ids, sessions, resamples=resamples).as_dict(),
        "sessions_with_a_wrong_mark": bootstrap.rate(session_ids, sessions > 0, resamples=resamples).as_dict(),
    }


def scenes_block(
    names: list[str],
    scene_sets: dict[str, scenes.SceneFaces],
    rosters: RosterSet,
    vectors: np.ndarray,
    *,
    seconds: float,
    fps: float,
    resamples: int,
) -> dict[str, object]:
    frames_total = int(seconds * fps)
    out: dict[str, object] = {}
    for kind, sf in scene_sets.items():
        per_policy: dict[str, object] = {}
        faces_per_frame = sf.faces_per_frame
        scene_found = [any(len(f) for f in scene) for scene in sf.frames]
        for name in names:
            policy = policies.get(name)
            marked: list[bool] = []
            accepted = reviewed = total = 0
            best_scores: list[float] = []
            clusters: list[str] = []
            for s, scene in enumerate(sf.frames):
                rows = [row for frame in scene for row in frame]
                clusters.append(rosters.identities[int(sf.sources[s])])
                if not rows:
                    marked.append(False)
                    continue
                r = s % len(rosters.rosters)
                students = [rosters.students[p] for p in rosters.rosters[r]]
                ids = [st.student_id for st in students]
                ds, _ = decide_faces(policy, enrollment_block(vectors, students), ids, sf.vectors[rows])
                by_row = dict(zip(rows, ds, strict=True))
                accepted += sum(d.outcome == "accept" for d in ds)
                reviewed += sum(d.outcome == "review" for d in ds)
                total += len(ds)
                best_scores.append(max(d.similarity for d in ds))
                tracker = AttendanceTracker(policy.thresholds, confirm_k=CONFIRM_K, window_seconds=CONFIRM_WINDOW)
                hit = False
                for f in range(frames_total):
                    now = START + timedelta(seconds=f / fps)
                    for row in scene[f % len(scene)]:
                        if tracker.observe_decision(by_row[row], now=now).outcome == "marked":
                            hit = True
                    if hit:
                        break
                marked.append(hit)
            per_policy[name] = {
                "scenes_that_got_a_student_marked": rate(clusters, np.asarray(marked), resamples),
                "faces_auto_accepted": round(accepted / total, 6) if total else None,
                "faces_suggested": round(reviewed / total, 6) if total else None,
                "faces_decided": total,
                "best_score_percentiles": {
                    str(p): round(float(np.percentile(best_scores, p)), 4) for p in (50, 90, 99)
                }
                if best_scores
                else None,
                "highest_score": round(max(best_scores), 4) if best_scores else None,
            }
        out[kind] = {
            "what": scenes.SCENES[kind][0],
            "scenes": len(sf.frames),
            "scenes_with_a_face": int(sum(scene_found)),
            "faces_per_frame_mean": round(float(np.mean(faces_per_frame)), 3),
            "detector_probability_min": round(float(sf.probability.min()), 4) if sf.probability.size else None,
            "policies": per_policy,
        }
    return out


def synthetic_block(names: list[str], rosters: RosterSet, vectors: np.ndarray, population: np.ndarray, seed: int = 7) -> dict[str, object]:
    out: dict[str, object] = {}
    targets = np.round(np.arange(0.40, 0.761, 0.01), 2)
    rng = np.random.default_rng(seed)
    look: dict[str, dict[str, list[float]]] = {}
    for mode in ("one_photo", "person"):
        look[mode] = {name: [] for name in names}
        for target in targets:
            counts = {name: 0 for name in names}
            asked = 0
            for r in range(min(30, len(rosters.rosters))):
                students = [rosters.students[p] for p in rosters.rosters[r]]
                ids = [s.student_id for s in students]
                block = enrollment_block(vectors, students)
                for position in range(5):
                    query = synthetic.lookalike(block[position], float(target), mode, rng)
                    asked += 1
                    for name in names:
                        decision = decide_faces(policies.get(name), block, ids, query[None, :])[0][0]
                        counts[name] += int(decision.outcome == "accept" and decision.student_id == ids[position])
            for name in names:
                look[mode][name].append(round(counts[name] / asked, 4))
    out["lookalike"] = {
        "targets": targets.tolist(),
        "auto_marked_share": look,
        "note": "share of synthetic look-alikes auto-accepted as the student they resemble; a static "
        "look-alike in front of the camera is marked within 3 frames whenever its frames are accepted",
    }
    # Hubs: replace roster position 0 by a synthetic generic enrollment around the average face.
    center = synthetic.mean_face(population)
    hubs: dict[str, object] = {}
    for spread in (0.35, 0.55):
        result = {name: {"unknown_auto_marked_as_hub": 0, "unknown_auto_marked_as_other": 0} for name in names}
        exposures = 0
        typical_sim = []
        for r in range(min(100, len(rosters.rosters))):
            students = [rosters.students[p] for p in rosters.rosters[r]]
            ids = [s.student_id for s in students]
            block = enrollment_block(vectors, students).copy()
            block[0] = synthetic.hub_enrollment(center, block.shape[1], spread, rng)
            unknown = [int(i) for i in rosters.unknown[r]]
            faces_u = vectors[unknown]
            typical_sim.append(float((faces_u @ block[0].T).max(axis=1).mean()))
            exposures += len(unknown)
            for name in names:
                ds, _ = decide_faces(policies.get(name), block, ids, faces_u)
                for d in ds:
                    if d.outcome == "accept":
                        key = "unknown_auto_marked_as_hub" if d.student_id == ids[0] else "unknown_auto_marked_as_other"
                        result[name][key] += 1
        pairwise = synthetic.hub_enrollment(center, 3, spread, np.random.default_rng(1))
        hubs[f"spread_{spread}"] = {
            "photo_agreement_within_hub": round(float((pairwise @ pairwise.T)[np.triu_indices(3, 1)].min()), 4),
            "unknown_faces": exposures,
            "mean_best_photo_score_of_an_unknown_face_against_the_hub": round(float(np.mean(typical_sim)), 4),
            "per_policy": {
                name: {
                    "as_hub_per_unknown_face": round(v["unknown_auto_marked_as_hub"] / exposures, 6),
                    "as_any_one_other_student_per_unknown_face": round(
                        v["unknown_auto_marked_as_other"] / exposures / (len(rosters.rosters[0]) - 1), 6
                    ),
                }
                for name, v in result.items()
            },
        }
    out["hub"] = hubs
    return out


def natural_hubness(fs, rosters: RosterSet, vectors: np.ndarray, names: list[str]) -> dict[str, object]:
    """Does a student whose photos resemble everybody draw the false accepts? Hubness = mean
    similarity of their enrollment photos to every other enrolled person's photos in the split."""
    students = rosters.students
    block = enrollment_block(vectors, students)
    everyone = block.reshape(-1, block.shape[-1])
    owner = np.repeat(np.arange(len(students)), block.shape[1])
    sims = np.einsum("spd,nd->spn", block, everyone).mean(axis=1)  # (students, all photos)
    hub = np.asarray([sims[i, owner != i].mean() for i in range(len(students))])
    genuine = fs.mask("genuine")
    exposures = np.zeros(len(students))
    for picks in rosters.rosters:
        exposures[picks] += len(rosters.unknown[0])
    out: dict[str, object] = {"hubness_percentiles": {str(p): round(float(np.percentile(hub, p)), 4) for p in (5, 50, 95, 99)}}
    quintile_edges = np.percentile(hub, [20, 40, 60, 80])
    bucket = np.searchsorted(quintile_edges, hub)
    for name in names:
        rows = per_face(fs, *parse_level(name))
        accepted_as = np.zeros(len(students))
        positions = rosters.rosters
        for row in np.nonzero(rows["unknown_auto_marked"] & ~genuine)[0]:
            accepted_as[positions[int(fs.roster[row])][int(fs.best[row])]] += 1
        per = accepted_as / np.maximum(exposures, 1)
        out[name] = {
            "unknown_auto_marked_per_exposure_by_hubness_quintile": [
                round(float(per[bucket == q].mean()), 6) for q in range(5)
            ],
            "spearman_hubness_vs_attracted": round(float(_spearman(hub, per)), 4),
            "share_of_false_accepts_drawn_by_top_5pct_hubs": round(
                float(accepted_as[hub >= np.percentile(hub, 95)].sum() / max(accepted_as.sum(), 1)), 4
            ),
        }
    return out


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--splits", default="dev")
    parser.add_argument("--policies", default="agree,agree+level:0.55,agree+level:0.60,agree+level:0.65,agree+level:0.70")
    parser.add_argument("--roster-sizes", default="20,40,80")
    parser.add_argument("--rosters", type=int, default=300)
    parser.add_argument("--session-rosters", type=int, default=100)
    parser.add_argument("--seconds", type=float, default=60.0)
    parser.add_argument("--fps", type=float, default=LIVE_FPS)
    parser.add_argument("--jitter-frames", type=int, default=4)
    parser.add_argument("--scenes", default="all", help="'all', 'none' or a comma list")
    parser.add_argument("--scene-strangers", type=int, default=150)
    parser.add_argument("--no-synthetic", action="store_true")
    parser.add_argument("--domain", action="store_true", help="also the one-low-grade-camera proxy")
    parser.add_argument("--cache-dir", type=Path, default=faces.default_cache_dir())
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--resamples", type=int, default=1000)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()

    started = time.monotonic()
    torch.set_num_threads(args.threads)
    evalset = lfw.build(folders_limit=900, strangers=60) if args.smoke else lfw.build()
    if args.smoke:
        args.rosters, args.session_rosters, args.resamples, args.scene_strangers = 10, 4, 50, 6
        args.roster_sizes = "6,10"
    detector = MtcnnFaceDetector()
    embedder = FaceEmbedder.stock_vggface2(torch_threads=args.threads)
    found = faces.detections(evalset, detector, args.cache_dir, label="detect")
    vectors, mask = faces.embeddings(
        evalset, found, faces.platform_crop(detector), embedder.embed, args.cache_dir,
        variant="baseline", model_version=embedder.info.model_version, label="baseline",
    )
    gallery = metrics.build_gallery(
        vectors, mask, evalset.identities, evalset.enrollable, [row.single for row in found],
        photos=ENROLL_PHOTOS, consistency=ENROLL_CONSISTENCY,
    )
    photos_of: dict[str, list[int]] = {}
    for index, name in enumerate(evalset.identities):
        if mask[index]:
            photos_of.setdefault(name, []).append(index)
    strangers_all = [i for i, person in enumerate(evalset.enrollable) if not person and mask[i]]
    names = args.policies.split(",")
    if names[0] != PLATFORM:
        names.insert(0, PLATFORM)
    sizes = [int(s) for s in args.roster_sizes.split(",")]
    scene_names = list(scenes.SCENES) if args.scenes == "all" else [] if args.scenes == "none" else args.scenes.split(",")

    result: dict[str, object] = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "eval_set": {"fingerprint": evalset.fingerprint, "images": len(evalset)},
        "model_version": embedder.info.model_version,
        "settings": {
            "accept": ACCEPT, "review": REVIEW, "margin": MARGIN, "confirm_k": CONFIRM_K,
            "confirm_window_seconds": CONFIRM_WINDOW, "live_fps": args.fps, "session_seconds": args.seconds,
            "roster_sizes": sizes, "rosters": args.rosters, "session_rosters": args.session_rosters,
            "jitter_frames": args.jitter_frames, "scene_strangers": args.scene_strangers, "resamples": args.resamples,
            "absent_share": 0.2, "unknown_per_roster": 60,
        },
        "policies": names,
        "splits": {},
    }

    for split in args.splits.split(","):
        members = set(splits.members(evalset.identities, split))
        students = [s for s in gallery.enrolled if s.enrollment[0] in members]
        strangers = [i for i in strangers_all if i in members]
        print(f"[{split}] {len(students)} enrolled people, {len(strangers)} strangers", file=sys.stderr, flush=True)
        split_out: dict[str, object] = {"enrolled": len(students), "strangers": len(strangers)}

        # Jittered frames: every stranger (static outsiders, scenes' sources) and each enrolled
        # person's first query photo (still students).
        firsts = sorted(int(s.queries[0]) for s in students)
        s_vec, s_ok = jitter.jittered_vectors(evalset, strangers, detector, embedder, args.cache_dir, frames=args.jitter_frames)
        g_vec, g_ok = jitter.jittered_vectors(evalset, firsts, detector, embedder, args.cache_dir, frames=args.jitter_frames)
        stranger_jitter = {i: (s_vec[k], s_ok[k]) for k, i in enumerate(strangers)}
        student_jitter = {i: (g_vec[k], g_ok[k]) for k, i in enumerate(firsts)}
        # How alike two jittered frames of one still photo are (the correlation K-of-T faces).
        same = []
        for vec, ok in list(stranger_jitter.values())[:300]:
            v = vec[ok]
            if len(v) >= 2:
                same.append(float((v[0] @ v[1:].T).mean()))
        split_out["jitter_frame_to_frame_similarity"] = {
            str(p): round(float(np.percentile(same, p)), 4) for p in (1, 5, 50)
        }

        per_size: dict[str, object] = {}
        rosters_by_size: dict[int, RosterSet] = {}
        for size in sizes:
            rosters = make_rosters(
                students, strangers, evalset.identities, split=split, size=size, count=args.rosters,
                unknown_per_roster=60, seed=3000 + size,
            )
            rosters_by_size[size] = rosters
            fs = face_scores(rosters, vectors, vectors, mask)
            block: dict[str, object] = {
                "reference_check": check_against_platform(
                    rosters, vectors, vectors, mask, policies.get(PLATFORM).thresholds, roster_limit=25
                ),
                "per_face": face_block(fs, names, args.resamples),
                "sweep": sweep(fs, np.round(np.arange(0.47, 0.801, 0.01), 3)),
                "hubness": natural_hubness(fs, rosters, vectors, names),
                "sessions": {},
            }
            for name in names:
                print(f"  [{split}] roster {size}: sessions {name}", file=sys.stderr, flush=True)
                block["sessions"][name] = sessions_block(  # type: ignore[index]
                    policies.get(name), rosters, vectors, mask, photos_of, stranger_jitter, student_jitter,
                    seconds=args.seconds, fps=args.fps, roster_limit=args.session_rosters, resamples=args.resamples,
                )
            per_size[f"roster{size}"] = block
            print(f"  [{split}] roster {size} done ({time.monotonic() - started:.0f} s)", file=sys.stderr, flush=True)
        split_out["rosters"] = per_size

        scene_rosters = rosters_by_size[40] if 40 in rosters_by_size else rosters_by_size[sizes[-1]]
        if scene_names:
            chosen = strangers[: args.scene_strangers]
            sets = {
                kind: scenes.scene_faces(kind, evalset, chosen, detector, embedder, args.cache_dir, frames=3)
                for kind in scene_names
            }
            split_out["scenes"] = scenes_block(
                names, sets, scene_rosters, vectors, seconds=args.seconds, fps=args.fps, resamples=args.resamples
            )
        if not args.no_synthetic:
            population = vectors[[i for i in members if mask[i]]]
            split_out["synthetic"] = synthetic_block(names, scene_rosters, vectors, population)
        if args.domain:
            listed = sorted(i for i in members)
            w_vec, w_ok = domains.webcam_vectors(evalset, listed, detector, embedder, args.cache_dir)
            keep = [s for s in students if all(w_ok[i] for i in s.enrollment)]
            domain_out: dict[str, object] = {"what": domains.DESCRIPTION, "enrolled_kept": len(keep)}
            for size in sizes:
                rosters = make_rosters(
                    keep, strangers, evalset.identities, split=split, size=size, count=args.rosters,
                    unknown_per_roster=60, seed=3000 + size,
                )
                fs_w = face_scores(rosters, w_vec, w_vec, w_ok)
                fs_c = face_scores(rosters, vectors, vectors, mask)
                domain_out[f"roster{size}"] = {
                    "clean": sweep(fs_c, np.round(np.arange(0.47, 0.801, 0.01), 3)),
                    "webcam": sweep(fs_w, np.round(np.arange(0.47, 0.801, 0.01), 3)),
                }
            split_out["domain"] = domain_out
        result["splits"][split] = split_out  # type: ignore[index]

    result["seconds"] = round(time.monotonic() - started, 1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {args.out} in {result['seconds']} s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
