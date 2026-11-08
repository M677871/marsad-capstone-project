"""Recognition benchmark: the numbers every recognition change is judged against.

    cd marsad/ML
    python evaluation/recognition_benchmark.py --variant baseline --out ../docs/ml_pipeline_results.json
    python evaluation/recognition_benchmark.py --variant baseline --latency      # adds per-frame cost

What it measures (harness/metrics.py says how):

* verification on all pairs of a fixed LFW subset: TAR at FAR 0.01%, 0.1% and 1%, the EER, and
  what MATCH_ACCEPT and MATCH_REVIEW mean on it;
* identification on simulated class rosters (30 students, and a large 200-student one), enrolled
  and decided exactly as the platform does: true accepts, wrong-person accepts, reviews, false
  rejects, and how unknown faces are treated;
* K-of-T sessions with the platform's tracker: time to mark, wrong marks, outsiders marked;
* optionally, latency per frame on CPU at the platform's thread count.

Detection and embeddings are cached in ~/.cache/mrsad_eval (or --cache-dir), outside the repo, so
re-running a variant is cheap and a new variant only recomputes what it changes. The results file
is merged, keyed by variant, so one file holds every experiment.

Nothing is trained and no image is written anywhere.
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

from harness import faces, lfw  # noqa: E402
from mrsad_ml import FaceEmbedder, MtcnnFaceDetector, Thresholds  # noqa: E402
from mrsad_ml import stack_faces as stack  # noqa: E402
from mrsad_ml.evaluation import metrics  # noqa: E402

#: The platform's settings (backend/app/core/config.py defaults; backend/.env does not override them).
ACCEPT, REVIEW, MARGIN = 0.47, 0.39, 0.05
CONFIRM_K, CONFIRM_WINDOW = 3, 10.0
ENROLL_PHOTOS, ENROLL_CONSISTENCY = 3, 0.60


#: The pipelines under test. Everything but the baseline changes how a vector is computed, so each
#: has its own model_version (embedding/tta.py, `derived_version`).
VARIANTS = {
    "baseline": "the platform: MTCNN's box crop, one forward pass",
    "flip-tta": "the box crop, averaged with its mirror image",
    "align-arcface": "five-point alignment to the ArcFace template",
    "align-mtcnn": "five-point alignment to MTCNN's mean landmark layout",
    "align-mtcnn+flip": "both of the above",
}


def variant_pipeline(name: str, detector: MtcnnFaceDetector, embedder: FaceEmbedder):  # type: ignore[no-untyped-def]
    """(crop function, embed function, embed-faces function for latency, model_version) for a variant."""
    if name not in VARIANTS:
        raise SystemExit(f"unknown variant {name!r}; one of: {', '.join(VARIANTS)}")
    from mrsad_ml import ALIGNMENT_TEMPLATES as TEMPLATES
    from mrsad_ml import align_face as align
    from mrsad_ml import alignment_tag
    from mrsad_ml import FlipAveragingEmbedder
    from mrsad_ml import derived_version

    model = FlipAveragingEmbedder(embedder) if name in ("flip-tta", "align-mtcnn+flip") else embedder
    version = model.info.model_version

    if name.startswith("align-"):
        template_name = name.removeprefix("align-").split("+")[0]
        template = TEMPLATES[template_name]
        version = derived_version(version, alignment_tag(template_name))

        def crop(image, face):  # type: ignore[no-untyped-def]
            return align(image, face.landmarks, template)

        def embed_faces(frame, found):  # type: ignore[no-untyped-def]
            return model.embed(torch.stack([align(frame, f.landmarks, template) for f in found]))

    else:
        crop = faces.platform_crop(detector)

        def embed_faces(frame, found):  # type: ignore[no-untyped-def]
            return model.embed(stack(found))

    def embed(crops):  # type: ignore[no-untyped-def]
        return model.embed(crops)

    return crop, embed, embed_faces, version


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--variant", default="baseline")
    parser.add_argument("--out", type=Path, default=None, help="JSON results file to merge into")
    parser.add_argument("--cache-dir", type=Path, default=faces.default_cache_dir())
    parser.add_argument("--threads", type=int, default=4, help="torch threads for the bulk run")
    parser.add_argument("--rosters", type=int, default=400)
    parser.add_argument("--roster-size", type=int, default=30)
    parser.add_argument("--large-roster-size", type=int, default=200)
    parser.add_argument("--large-rosters", type=int, default=50)
    parser.add_argument("--session-rosters", type=int, default=100)
    parser.add_argument("--latency", action="store_true", help="also time each stage per frame")
    parser.add_argument("--latency-threads", type=int, default=2, help="the platform's default")
    parser.add_argument("--smoke", action="store_true", help="a tiny subset, to check the harness runs")
    parser.add_argument("--accept", type=float, default=ACCEPT, help="MATCH_ACCEPT under test")
    parser.add_argument("--review", type=float, default=REVIEW, help="MATCH_REVIEW under test")
    parser.add_argument("--margin", type=float, default=MARGIN, help="MATCH_MARGIN under test")
    parser.add_argument("--combine", choices=("max", "mean", "centroid"), default="max",
                        help="how a student's enrollment photos become one score (the platform: max)")
    parser.add_argument("--label", default=None, help="key for the results file (default: the variant)")
    args = parser.parse_args()

    started = time.monotonic()
    evalset = lfw.build(folders_limit=600, strangers=40) if args.smoke else lfw.build()
    if args.smoke:
        args.rosters, args.roster_size, args.large_rosters, args.large_roster_size = 20, 5, 5, 8
        args.session_rosters = 5
    detector = MtcnnFaceDetector()
    embedder = FaceEmbedder.stock_vggface2(torch_threads=args.threads)
    print(
        f"{len(evalset)} images ({sum(evalset.enrollable)} of people, "
        f"{len(evalset) - sum(evalset.enrollable)} strangers), set {evalset.fingerprint}",
        file=sys.stderr,
    )

    found = faces.detections(evalset, detector, args.cache_dir, label="detect")
    crop, embed, embed_faces, model_version = variant_pipeline(args.variant, detector, embedder)
    vectors, mask = faces.embeddings(
        evalset,
        found,
        crop,
        embed,
        args.cache_dir,
        variant=args.variant,
        model_version=model_version,
        label=args.variant,
    )

    result: dict[str, object] = {
        "variant": args.variant,
        "label": args.label or args.variant,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "eval_set": {
            "fingerprint": evalset.fingerprint,
            "images": len(evalset),
            "people_images": int(sum(evalset.enrollable)),
            "stranger_images": int(len(evalset) - sum(evalset.enrollable)),
            "people": len({n for n, p in zip(evalset.identities, evalset.enrollable, strict=True) if p}),
        },
        "model": {
            "source": embedder.info.source,
            "base_model_version": embedder.info.model_version,
            "model_version": model_version,
            "pipeline": VARIANTS[args.variant],
        },
        "detector": {
            "margin": detector._mtcnn.margin,  # noqa: SLF001
            "min_face_size": detector.min_face_size,
            "min_probability": detector.min_probability,
        },
        "detection": {
            "no_face": int(sum(1 for row in found if row.subject is None)),
            "single_face": int(sum(1 for row in found if row.single)),
            "several_faces": int(sum(1 for row in found if len(row.faces) > 1)),
        },
        "settings": {
            "match_accept": args.accept,
            "match_review": args.review,
            "match_margin": args.margin,
            "combine": args.combine,
            "confirm_k": CONFIRM_K,
            "confirm_window_seconds": CONFIRM_WINDOW,
            "enroll_photos": ENROLL_PHOTOS,
            "enroll_consistency": ENROLL_CONSISTENCY,
        },
    }
    if args.variant == "baseline":
        result["platform_check"] = faces.check_against_platform(evalset, found, detector, embedder, vectors)
        print(f"platform check: {result['platform_check']}", file=sys.stderr)

    thresholds = Thresholds(accept=args.accept, review=args.review, margin=args.margin)
    result["verification"] = metrics.verification(
        vectors, mask, evalset.identities, evalset.enrollable, accept=args.accept, review=args.review
    )

    single = [row.single for row in found]
    gallery = metrics.build_gallery(
        vectors,
        mask,
        evalset.identities,
        evalset.enrollable,
        single,
        photos=ENROLL_PHOTOS,
        consistency=ENROLL_CONSISTENCY,
    )
    weakest = np.asarray(gallery.weakest_pairs)
    result["enrollment"] = {
        "people": len({n for n, p in zip(evalset.identities, evalset.enrollable, strict=True) if p}),
        "enrolled": len(gallery.enrolled),
        "too_few_single_face_photos": gallery.too_few_single_face_photos,
        "refused_inconsistent": gallery.refused_inconsistent,
        "no_query_photo_left": gallery.no_query_left,
        "photos_skipped_for_not_one_face": gallery.skipped_photos_not_single,
        "weakest_pair_median": float(np.median(weakest)),
        "weakest_pair_p05": float(np.percentile(weakest, 5)),
    }
    unknown_pool = [i for i, person in enumerate(evalset.enrollable) if not person and mask[i]]

    small, used = metrics.identification(
        vectors,
        gallery,
        unknown_pool,
        thresholds,
        roster_size=args.roster_size,
        rosters=args.rosters,
        unknown_per_roster=60,
        combine=args.combine,
    )
    large, _ = metrics.identification(
        vectors,
        gallery,
        unknown_pool,
        thresholds,
        roster_size=args.large_roster_size,
        rosters=args.large_rosters,
        unknown_per_roster=200,
        seed=2027,
        combine=args.combine,
    )
    result["identification"] = {
        f"roster_{args.roster_size}x{args.rosters}": small.as_dict(),
        f"roster_{args.large_roster_size}x{args.large_rosters}": large.as_dict(),
    }
    result["sessions"] = metrics.sessions(
        vectors,
        mask,
        used[: args.session_rosters],
        evalset.identities,
        thresholds,
        confirm_k=CONFIRM_K,
        window_seconds=CONFIRM_WINDOW,
        combine=args.combine,
    )

    if args.latency:
        from harness import latency

        objects = None
        try:
            from mrsad_ml import YoloObjectDetector

            weights = HERE.parents[1] / "backend" / "yolo11n.pt"
            objects = YoloObjectDetector(weights if weights.is_file() else "yolo11n.pt")
        except Exception as exc:  # noqa: BLE001 - YOLO is optional for the recognition numbers
            print(f"YOLO unavailable, latency without it: {exc}", file=sys.stderr)
        result["latency"] = latency.measure(
            detector=detector, embed_faces=embed_faces, objects=objects, threads=args.latency_threads
        )

    result["seconds"] = round(time.monotonic() - started, 1)
    result["environment"] = {"python": platform.python_version(), "machine": platform.processor()}
    print(json.dumps(result, indent=1))
    if args.out:
        existing = json.loads(args.out.read_text(encoding="utf-8")) if args.out.is_file() else {}
        existing[args.label or args.variant] = result
        args.out.write_text(json.dumps(existing, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
