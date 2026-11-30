"""Accuracy, precision, recall and F1 of Mrsad's two models on held-out data, as two SVG charts.

One command runs both evaluations from the images and redraws both charts (from the repo root):

    marsad/backend/.venv/Scripts/python.exe -I \
        marsad/ML/evaluation/metrics_charts/make_metrics_charts.py \
        --vggface2 <VGGFace2 folder> --coco <COCO folder> --lfw <lfw_funneled folder>

`--render-only` redraws the two SVGs from the saved metrics without running a model.

Attendance (face recognition), on the VGGFace2 test split: 500 identities that the stock model
never saw (it was trained on VGGFace2's training split only). 100 of them are enrolled the way a
director enrolls a student (3 photos, exactly one face each, weakest pair >= ENROLL_CONSISTENCY;
a refused photo or batch is retaken with the person's next photos, as a director would, so the
roster is the first 100 people in the seeded order, not the easiest ones). 5 other photos of each
are probes, never used for enrollment. The other 400 identities are strangers, one photo each. Every
probe goes through the platform's own rule against that 100-student roster: the best student per
face (MATCH_COMBINE max), `decide` with MATCH_ACCEPT / MATCH_REVIEW / MATCH_MARGIN, the two-photo
agreement guard, then MATCH_AUTO_MARK_LEVEL. Only an accept marks a student present; a review is
a suggestion for the instructor and counts as not marked. The 3-in-10-s confirmation (CONFIRM_K)
needs a video stream and is not applied: these are per-image decisions.

Proctoring (the phone check's detector), on COCO val2017: every image, positive when COCO
annotates at least one cell phone in it, predicted positive when the platform's YOLO detector
keeps at least one phone at YOLO_PHONE_CONFIDENCE. The seat zone and the 3-s duration that turn a
detection into an event need exam video and are not applied. The other checks (face not visible,
a second person in a seat) are per seat over time and cannot be measured on still images.

Every threshold is the platform's live default, taken from mrsad_ml's config classes and checked
against the backend's settings source (read as text, never imported, so no .env is loaded).
Nothing is tuned here. The sampling uses a fixed seed, so a rerun reproduces every number.
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import io
import json
import sys
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date
from importlib import metadata
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import numpy as np
import torch
from PIL import Image

from mrsad_ml import (
    DECISION_CANDIDATES,
    EMBEDDING_DIMENSIONS,
    AgreementConfig,
    AutoMarkConfig,
    BatchLayoutConfig,
    Candidate,
    EmbedderConfig,
    FaceDetectorConfig,
    MatchDecision,
    MatchingConfig,
    ModelLoader,
    ObjectDetectorConfig,
    Thresholds,
    consistency,
    decide,
    require_agreement,
    require_auto_mark_level,
    two_best_mean,
)

HERE = Path(__file__).resolve().parent
MARSAD = HERE.parents[2]
RESULTS = HERE / "results"
DOCS = MARSAD / "docs" / "ai-ml"
CHARTS = {
    "attendance": Path("face-recognition") / "attendance-metrics.svg",
    "proctoring": Path("proctoring") / "proctoring-metrics.svg",
}
SCRIPT = "marsad/ML/evaluation/metrics_charts/make_metrics_charts.py"

SEED = 20261129
ENROLLED_STUDENTS = 100
ENROLL_PHOTOS = 3  # ENROLL_MIN_PHOTOS: the fewest photos the platform accepts
PROBES_PER_STUDENT = 5
STRANGER_PROBES = 1
# How many batches of photos a director retakes before giving up on enrolling someone.
MAX_ENROLL_BATCHES = 10
# The labelled person is the detected face lying mostly inside VGGFace2's own (loose) face box.
SUBJECT_INSIDE_BOX = 0.5

# The backend settings these numbers must equal: (file, field) -> the value used here.
TORCH_THREADS = 2  # INFERENCE_TORCH_THREADS
ENROLL_CONSISTENCY = 0.60  # ENROLL_CONSISTENCY (a backend setting with no mrsad_ml config class)


@dataclass(frozen=True)
class Live:
    """The live configuration this run evaluates."""

    matching: MatchingConfig
    agreement: AgreementConfig
    auto_mark: AutoMarkConfig
    faces: FaceDetectorConfig
    objects: ObjectDetectorConfig
    multi_face_channels_last: bool

    @property
    def thresholds(self) -> Thresholds:
        m = self.matching
        return Thresholds(accept=m.accept, review=m.review, margin=m.margin)


def live_configuration() -> Live:
    return Live(
        matching=MatchingConfig(),
        agreement=AgreementConfig(),
        auto_mark=AutoMarkConfig(),
        faces=FaceDetectorConfig(),
        objects=ObjectDetectorConfig(),
        multi_face_channels_last=True,  # INFERENCE_MULTI_FACE_CHANNELS_LAST
    )


def _defaults_in(source: Path) -> dict[str, Any]:
    """`name: type = value` and `name: type = Field(default=value)` in a settings class."""
    found: dict[str, Any] = {}
    for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
        if not (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)):
            continue
        value = node.value
        if isinstance(value, ast.Call):
            value = next((k.value for k in value.keywords if k.arg == "default"), None)
        if isinstance(value, ast.Constant):
            found[node.target.id] = value.value
    return found


def check_against_backend(live: Live) -> dict[str, Any]:
    """Fail unless every number used here is the backend's live default."""
    config = MARSAD / "backend" / "app" / "core" / "config"
    backend = {**_defaults_in(config / "recognition.py"), **_defaults_in(config / "proctoring.py")}
    expected = {
        "match_accept": live.matching.accept,
        "match_review": live.matching.review,
        "match_margin": live.matching.margin,
        "match_combine": live.matching.combine,
        "match_two_photo_agreement": live.agreement.enabled,
        "match_auto_mark_level": live.auto_mark.level,
        "enroll_consistency": ENROLL_CONSISTENCY,
        "mtcnn_margin": live.faces.margin,
        "mtcnn_min_face_size": live.faces.min_face_size,
        "mtcnn_min_probability": live.faces.min_probability,
        "face_checkpoint_source": "vggface2",
        "inference_torch_threads": TORCH_THREADS,
        "inference_multi_face_channels_last": live.multi_face_channels_last,
        "yolo_weights": live.objects.weights,
        "yolo_image_size": live.objects.image_size,
        "yolo_person_confidence": live.objects.person_confidence,
        "yolo_phone_confidence": live.objects.phone_confidence,
    }
    wrong = {k: (v, backend.get(k)) for k, v in expected.items() if backend.get(k) != v}
    if wrong:
        raise SystemExit(f"these differ from the backend's defaults (used, backend): {wrong}")
    return expected


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_image(path: Path) -> Image.Image:
    """As the inference pool does: the file's bytes, decoded and converted to RGB."""
    with Image.open(io.BytesIO(path.read_bytes())) as handle:
        return handle.convert("RGB")


def versions() -> dict[str, str]:
    names = ("torch", "torchvision", "facenet-pytorch", "ultralytics", "numpy", "pillow")
    return {name: metadata.version(name) for name in names}


def ratio(numerator: int, denominator: int) -> dict[str, Any]:
    value = numerator / denominator if denominator else None
    return {"value": value, "numerator": numerator, "denominator": denominator}


# --------------------------------------------------------------------------- attendance


@dataclass(frozen=True)
class FaceSet:
    """One image, as the platform's recognition pipeline sees it."""

    count: int
    subject: int | None
    vectors: np.ndarray  # (faces, 512)


class Vggface2:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.images = root / "test"
        meta = root / "meta"
        names = (meta / "test_list.txt").read_text(encoding="utf-8").split()
        self.by_identity: dict[str, list[str]] = {}
        for name in names:
            self.by_identity.setdefault(name.split("/")[0], []).append(name)
        self.boxes: dict[str, tuple[float, float, float, float]] = {}
        with (meta / "bb_landmark" / "loose_bb_test.csv").open(encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                x, y, w, h = (float(row[k]) for k in ("X", "Y", "W", "H"))
                self.boxes[row["NAME_ID"] + ".jpg"] = (x, y, x + w, y + h)
        self.names: dict[str, str] = {}
        self.flags: dict[str, int] = {}
        with (meta / "identity_meta.csv").open(encoding="utf-8") as handle:
            for row in csv.reader(handle, skipinitialspace=True):
                if row and row[0].startswith("n"):
                    self.names[row[0]] = row[1].strip().strip('"')
                    self.flags[row[0]] = int(row[3])
        self.test_list_sha256 = sha256(meta / "test_list.txt")
        self.test_list_size = len(names)

    def order(self, identity: str) -> list[str]:
        """This identity's images in a fixed shuffled order (independent of the others)."""
        images = sorted(self.by_identity[identity])
        rng = np.random.default_rng([SEED, int(identity[1:])])
        return [images[i] for i in rng.permutation(len(images))]


def subject_of(
    boxes: list[tuple[float, ...]], label: tuple[float, float, float, float]
) -> int | None:
    """The detected face that lies mostly inside the labelled box; the most confident on a tie."""
    best: int | None = None
    best_inside = SUBJECT_INSIDE_BOX
    for index, (x1, y1, x2, y2) in enumerate(boxes):
        area = max(x2 - x1, 0.0) * max(y2 - y1, 0.0)
        if area <= 0:
            continue
        w = max(0.0, min(x2, label[2]) - max(x1, label[0]))
        h = max(0.0, min(y2, label[3]) - max(y1, label[1]))
        inside = w * h / area
        if inside > best_inside or (best is None and inside >= best_inside):
            best, best_inside = index, inside
    return best


def platform_decision(
    vector: np.ndarray, gallery: np.ndarray, ids: list[uuid.UUID], live: Live
) -> tuple[MatchDecision, MatchDecision, MatchDecision, float | None]:
    """One face against one roster, step by step as live_attendance_service.process_frame does."""
    photo = gallery @ vector  # (students, photos) cosine similarities
    scores = photo.max(axis=1)  # MATCH_COMBINE=max: the best photo per student
    order = np.argsort(-scores, kind="stable")[:DECISION_CANDIDATES]
    thresholds = live.thresholds
    decided = decide([Candidate(ids[i], float(scores[i])) for i in order], thresholds)
    # guard_confirmed_twins: no pair is confirmed distinct in this roster, so it changes nothing.
    agreed, agreement = decided, None
    if live.agreement.enabled and decided.outcome != "reject" and decided.student_id is not None:
        agreement = two_best_mean(photo[ids.index(decided.student_id)].tolist())
        agreed = require_agreement(decided, agreement, thresholds)
    final = require_auto_mark_level(agreed, live.auto_mark.level)
    return decided, agreed, final, agreement


def run_attendance(
    data: Vggface2, models: ModelLoader, live: Live, lfw: Path | None
) -> dict[str, Any]:
    recognition = models.recognition()
    seen: dict[str, FaceSet] = {}
    detector_errors: list[dict[str, Any]] = []

    def faces_in(name: str) -> FaceSet:
        if name not in seen:
            image = read_image(data.images / name)
            try:
                found = recognition.faces(image)
            except ValueError as exc:
                # facenet-pytorch's MTCNN raises on an image too small for any detection scale
                # (torch.cat of no boxes) instead of finding nothing; the platform does not
                # catch it either. Nobody can be marked from such an image: count it as no face.
                if "non-empty list of Tensors" not in str(exc):
                    raise
                detector_errors.append({"image": name, "size": list(image.size)})
                found = []
            vectors = np.asarray([face.embedding for face in found], dtype=np.float64)
            subject = subject_of([face.box for face in found], data.boxes[name])
            vectors = vectors.reshape(len(found), EMBEDDING_DIMENSIONS)  # also when no face
            seen[name] = FaceSet(len(found), subject, vectors)
            if len(seen) % 200 == 0:
                print(f"  attendance: {len(seen)} images through the pipeline", file=sys.stderr)
        return seen[name]

    identities = sorted(data.by_identity)
    shuffled = [identities[i] for i in np.random.default_rng(SEED).permutation(len(identities))]

    enrolled: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    for identity in shuffled:
        if len(enrolled) == ENROLLED_STUDENTS:
            break
        images = data.order(identity)
        # A photo enrollment refuses (no face, or more than one) is retaken: the next one is used.
        eligible: list[str] = []
        skipped = 0
        batches: list[float] = []
        accepted: list[str] | None = None
        for name in images[PROBES_PER_STUDENT:]:
            found = faces_in(name)
            if not (found.count == 1 and found.subject == 0):
                skipped += 1
                continue
            eligible.append(name)
            if len(eligible) < ENROLL_PHOTOS:
                continue
            # A batch refused as inconsistent is retaken as a whole: the next three photos.
            vectors = np.stack([faces_in(photo).vectors[0] for photo in eligible])
            weakest = consistency(
                float(vectors[i] @ vectors[j])
                for i in range(len(vectors))
                for j in range(i + 1, len(vectors))
            )
            batches.append(weakest)
            if weakest >= ENROLL_CONSISTENCY:
                accepted = eligible
                break
            eligible = []
            if len(batches) == MAX_ENROLL_BATCHES:
                break
        if accepted is None:
            refused.append({"identity": identity, "batches_tried": len(batches)})
            continue
        enrolled.append(
            {
                "identity": identity,
                "photos": accepted,
                "photos_retaken_not_single_face": skipped,
                "batches_retaken_inconsistent": len(batches) - 1,
                "weakest_pair": batches[-1],
                "probes": images[:PROBES_PER_STUDENT],
            }
        )
    if len(enrolled) < ENROLLED_STUDENTS:
        raise SystemExit(f"only {len(enrolled)} identities could be enrolled")

    on_roster = {student["identity"] for student in enrolled}
    strangers = [identity for identity in shuffled if identity not in on_roster]
    ids = [uuid.uuid5(uuid.NAMESPACE_URL, f"vggface2:{s['identity']}") for s in enrolled]
    by_id = {sid: s["identity"] for sid, s in zip(ids, enrolled, strict=True)}
    gallery = np.stack([np.stack([faces_in(n).vectors[0] for n in s["photos"]]) for s in enrolled])
    gallery /= np.linalg.norm(gallery, axis=2, keepdims=True)

    probes = [(s["identity"], name, "enrolled") for s in enrolled for name in s["probes"]]
    probes += [
        (identity, name, "stranger")
        for identity in strangers
        for name in data.order(identity)[:STRANGER_PROBES]
    ]
    used_for_enrollment = {name for s in enrolled for name in s["photos"]}
    reused = len(used_for_enrollment & {name for _, name, _ in probes})
    if reused:
        raise SystemExit(f"{reused} probe images were also enrollment photos")

    rows: list[dict[str, Any]] = []
    for identity, name, role in probes:
        found = faces_in(name)
        row: dict[str, Any] = {
            "probe": name,
            "identity": identity,
            "role": role,
            "faces_detected": found.count,
            "subject_detected": found.subject is not None,
            "decide": "",
            "after_agreement": "",
            "final": "no_face",
            "decided_identity": "",
            "similarity": "",
            "runner_up": "",
            "two_photo_mean": "",
        }
        if found.subject is not None:
            vector = found.vectors[found.subject]
            vector = vector / np.linalg.norm(vector)
            decided, agreed, final, agreement = platform_decision(vector, gallery, ids, live)
            row.update(
                decide=decided.outcome,
                after_agreement=agreed.outcome,
                final=final.outcome,
                decided_identity=by_id[final.student_id] if final.student_id else "",
                similarity=f"{final.similarity:.6f}",
                runner_up="" if final.runner_up is None else f"{final.runner_up:.6f}",
                two_photo_mean="" if agreement is None else f"{agreement:.6f}",
            )
        marked = row["final"] == "accept"
        if role == "enrolled":
            if marked and row["decided_identity"] == identity:
                row["cell"] = "TP"
            elif marked:
                row["cell"] = "FP"  # marked present as another student
            else:
                row["cell"] = "FN"
        else:
            row["cell"] = "FP" if marked else "TN"
        rows.append(row)

    cells = Counter(row["cell"] for row in rows)
    tp, fp, fn, tn = (cells[k] for k in ("TP", "FP", "FN", "TN"))
    wrong_student = sum(1 for r in rows if r["role"] == "enrolled" and r["cell"] == "FP")
    positives = sum(1 for r in rows if r["role"] == "enrolled")
    negatives = len(rows) - positives
    metrics = {
        "accuracy": ratio(tp + tn, len(rows)),
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, positives),
        "f1": ratio(2 * tp, 2 * tp + fp + fn + wrong_student),
    }
    not_marked = Counter(r["final"] for r in rows if r["role"] == "enrolled" and r["cell"] == "FN")
    stranger_outcomes = Counter(r["final"] for r in rows if r["role"] == "stranger")

    held_out = {
        "test_identities": len(data.by_identity),
        "test_images_listed": data.test_list_size,
        "train_identities_in_identity_meta": sum(1 for flag in data.flags.values() if flag == 1),
        "test_identities_not_flagged_test": sum(
            1 for identity in data.by_identity if data.flags.get(identity) != 0
        ),
        "enrollment_photos_also_probes": reused,
        "probe_images_distinct": len({name for _, name, _ in probes}) == len(probes),
        "model_training_data": (
            "VGGFace2 training split only (facenet-pytorch 'vggface2' = David Sandberg's "
            "20180402-114759 checkpoint; his wiki: only the training part of the dataset is used)"
        ),
        "thresholds_tuned_on": (
            "LFW (2026-09-18 calibration and the 2026-11 DEV half); never VGGFace2"
        ),
    }
    train_list = data.root / "meta" / "train_list.txt"
    if train_list.is_file():
        train_identities = {
            line.split("/")[0] for line in train_list.read_text(encoding="utf-8").split()
        }
        held_out["train_identities"] = len(train_identities)
        held_out["test_identities_also_in_train_list"] = len(
            train_identities & set(data.by_identity)
        )
    sensitivity: dict[str, Any] = {}
    if lfw is not None:
        lfw_names = {p.name.lower() for p in lfw.iterdir() if p.is_dir()}
        shared = {i for i in data.by_identity if data.names.get(i, "").lower() in lfw_names}
        held_out["test_identities_whose_name_is_also_an_lfw_person"] = len(shared)
        keep = [r for r in rows if r["identity"] not in shared]
        kept = Counter(r["cell"] for r in keep)
        kept_wrong = sum(1 for r in keep if r["role"] == "enrolled" and r["cell"] == "FP")
        kept_pos = sum(1 for r in keep if r["role"] == "enrolled")
        sensitivity = {
            "note": "the same decisions, counting only probes of people not named in LFW",
            "probes": len(keep),
            "counts": dict(sorted(kept.items())),
            "accuracy": ratio(kept["TP"] + kept["TN"], len(keep)),
            "precision": ratio(kept["TP"], kept["TP"] + kept["FP"]),
            "recall": ratio(kept["TP"], kept_pos),
            "f1": ratio(2 * kept["TP"], 2 * kept["TP"] + kept["FP"] + kept["FN"] + kept_wrong),
        }

    return {
        "model": {
            "name": "MTCNN + InceptionResnetV1, stock VGGFace2 weights",
            "model_version": recognition.info.model_version,
            "source": recognition.info.source,
        },
        "dataset": {
            "name": "VGGFace2 test split (benchmark)",
            "test_list_sha256": data.test_list_sha256,
            "enrolled_students": len(enrolled),
            "enrollment_photos_each": ENROLL_PHOTOS,
            "probes_per_student": PROBES_PER_STUDENT,
            "strangers": len(strangers),
            "probes_per_stranger": STRANGER_PROBES,
            "identities_refused_at_enrollment": len(refused),
            "students_needing_a_retaken_batch": sum(
                1 for s in enrolled if s["batches_retaken_inconsistent"]
            ),
            "max_batches_per_student": MAX_ENROLL_BATCHES,
            "images_through_the_pipeline": len(seen),
            "images_the_detector_raised_on": detector_errors,
        },
        "unit": "one face image = one decision (the labelled person's face in the image)",
        "positive": (
            "a photo of an enrolled student, correct only when that student is marked present"
        ),
        "negative": "a photo of a stranger who is not on the roster",
        "counts": {
            "n": len(rows),
            "positives": positives,
            "negatives": negatives,
            "tp": tp,
            "fp": fp,
            "fp_stranger_marked": fp - wrong_student,
            "fp_student_marked_as_another": wrong_student,
            "fn": fn,
            "tn": tn,
        },
        "not_marked_breakdown": dict(sorted(not_marked.items())),
        "stranger_outcomes": dict(sorted(stranger_outcomes.items())),
        "metrics": metrics,
        "definitions": {
            "accuracy": "(TP + TN) / n",
            "precision": "TP / (TP + FP)",
            "recall": (
                "TP / positives (an enrolled photo marked as another student counts against it too)"
            ),
            "f1": "2PR / (P + R) = 2TP / (2TP + FP + FN + students marked as another)",
        },
        "held_out_checks": held_out,
        "sensitivity_without_lfw_names": sensitivity,
        "enrolled": enrolled,
        "refused": refused,
        "_rows": rows,
    }


# --------------------------------------------------------------------------- proctoring


def run_proctoring(coco: Path, models: ModelLoader, live: Live, weights: Path) -> dict[str, Any]:
    annotations = coco / "annotations" / "instances_val2017.json"
    data = json.loads(annotations.read_text(encoding="utf-8"))
    phone = next(c["id"] for c in data["categories"] if c["name"] == "cell phone")
    phones = Counter(a["image_id"] for a in data["annotations"] if a["category_id"] == phone)
    largest: dict[int, float] = {}
    for a in data["annotations"]:
        if a["category_id"] == phone:
            largest[a["image_id"]] = max(largest.get(a["image_id"], 0.0), float(a["area"]))
    crowd = sum(1 for a in data["annotations"] if a["category_id"] == phone and a.get("iscrowd"))
    images = sorted(data["images"], key=lambda image: image["id"])

    detector = models.object_detector()
    rows: list[dict[str, Any]] = []
    started = time.monotonic()
    for index, image in enumerate(images):
        found = detector.detect(read_image(coco / "val2017" / image["file_name"]))
        actual = phones[image["id"]] > 0
        predicted = len(found.phones) > 0
        rows.append(
            {
                "image_id": image["id"],
                "file_name": image["file_name"],
                "phones_annotated": phones[image["id"]],
                "phones_detected": len(found.phones),
                "best_phone_confidence": (
                    f"{max(d.confidence for d in found.phones):.6f}" if found.phones else ""
                ),
                "actual": int(actual),
                "predicted": int(predicted),
                "cell": ("TP" if predicted else "FN") if actual else ("FP" if predicted else "TN"),
            }
        )
        if index % 500 == 0:
            rate = (index + 1) / max(time.monotonic() - started, 1e-6)
            print(f"  proctoring: {index + 1}/{len(images)} ({rate:.1f}/s)", file=sys.stderr)

    cells = Counter(row["cell"] for row in rows)
    # COCO's own area bands (small < 32x32 px, medium < 96x96 px), on each image's largest phone.
    bands: dict[str, Counter[str]] = {}
    for row in rows:
        if row["actual"]:
            area = largest[row["image_id"]]
            band = "small" if area < 32**2 else "medium" if area < 96**2 else "large"
            bands.setdefault(band, Counter())[row["cell"]] += 1
    by_size = {
        band: ratio(bands[band]["TP"], bands[band]["TP"] + bands[band]["FN"])
        for band in ("small", "medium", "large")
        if band in bands
    }
    tp, fp, fn, tn = (cells[k] for k in ("TP", "FP", "FN", "TN"))
    held_out: dict[str, Any] = {
        "model_training_data": "COCO train2017 (Ultralytics' stock yolo11n.pt)",
        "caveat": (
            "Ultralytics uses val2017 as the validation set while training (checkpoint "
            "selection), so it is not unseen in the strictest sense; it is never trained on"
        ),
        "thresholds_tuned_on": "none: 0.25 is the platform's design choice (Ultralytics' default)",
    }
    train_captions = coco / "annotations" / "captions_train2017.json"
    if train_captions.is_file():
        train = json.loads(train_captions.read_text(encoding="utf-8"))
        train_ids = {image["id"] for image in train["images"]}
        train_files = {image["file_name"] for image in train["images"]}
        held_out["train2017_images"] = len(train_ids)
        held_out["val_image_ids_also_in_train2017"] = len({i["id"] for i in images} & train_ids)
        held_out["val_file_names_also_in_train2017"] = len(
            {i["file_name"] for i in images} & train_files
        )
    return {
        "model": {
            "name": "YOLO11n, stock COCO weights",
            "weights_sha256": sha256(weights),
            "image_size": live.objects.image_size,
            "phone_confidence": live.objects.phone_confidence,
        },
        "dataset": {
            "name": "COCO val2017 (generic benchmark, not exam-room footage)",
            "annotations_sha256": sha256(annotations),
            "images": len(images),
            "phone_category_id": phone,
            "phone_annotations": sum(phones.values()),
            "phone_annotations_crowd": crowd,
        },
        "unit": "one image = one decision",
        "positive": "COCO annotates at least one cell phone in the image",
        "negative": "no cell phone annotated in the image",
        "counts": {
            "n": len(rows),
            "positives": tp + fn,
            "negatives": fp + tn,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
        },
        "metrics": {
            "accuracy": ratio(tp + tn, len(rows)),
            "precision": ratio(tp, tp + fp),
            "recall": ratio(tp, tp + fn),
            "f1": ratio(2 * tp, 2 * tp + fp + fn),
        },
        "definitions": {
            "accuracy": "(TP + TN) / n",
            "precision": "TP / (TP + FP)",
            "recall": "TP / (TP + FN)",
            "f1": "2PR / (P + R) = 2TP / (2TP + FP + FN)",
        },
        "held_out_checks": held_out,
        "recall_by_largest_phone_size": by_size,
        "_rows": rows,
    }


# --------------------------------------------------------------------------- the charts

FONT = '"Segoe UI","Helvetica Neue",Helvetica,Arial,sans-serif'
INK, INK_2, INK_3 = "#0f172a", "#334155", "#64748b"
GRID, AXIS = "#e2e8f0", "#cbd5e1"
AI = "#c2410c"  # the diagrams' AI colour (orange-700)
RAMP = ["#ffedd5", "#fed7aa", "#fdba74", "#fb923c", "#f97316", "#ea580c", "#c2410c"]
DARK_LABEL = "#431407"
WIDTH, HEIGHT = 1120, 640


def _luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(a: str, b: str) -> float:
    high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def label_on(fill: str) -> str:
    return "#ffffff" if _contrast("#ffffff", fill) >= _contrast(DARK_LABEL, fill) else DARK_LABEL


def frac(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def shade(share: float | None) -> str:
    return RAMP[min(len(RAMP) - 1, round((share or 0.0) * (len(RAMP) - 1)))]


def pct(value: float | None) -> str:
    return "n/a" if value is None else f"{100 * value:.1f}%"


def text(
    x: float,
    y: float,
    body: str,
    *,
    size: float = 13,
    weight: int = 400,
    fill: str = INK,
    anchor: str = "start",
    cls: str = "",
) -> str:
    klass = f' class="{cls}"' if cls else ""
    return (
        f'<text x="{x:g}" y="{y:g}" font-size="{size:g}" font-weight="{weight}" fill="{fill}" '
        f'text-anchor="{anchor}"{klass}>{escape(body)}</text>'
    )


def top_rounded_bar(x: float, y: float, w: float, base: float, r: float = 4) -> str:
    if base - y < r:
        return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{base - y:g}" fill="{AI}"/>'
    return (
        f'<path d="M{x:g},{base:g} V{y + r:g} Q{x:g},{y:g} {x + r:g},{y:g} H{x + w - r:g} '
        f'Q{x + w:g},{y:g} {x + w:g},{y + r:g} V{base:g} Z" fill="{AI}"/>'
    )


@dataclass(frozen=True)
class Cell:
    tag: str
    count: int
    caption: str
    share: float | None
    share_text: str


@dataclass(frozen=True)
class Chart:
    title: str
    subtitle: list[str]
    rows: tuple[str, str]
    row_counts: tuple[str, str]
    columns: tuple[str, str]
    cells: tuple[Cell, Cell, Cell, Cell]  # TP, FN, FP, TN (row by row)
    matrix_note: list[str]
    metrics: dict[str, Any]
    footer: list[str]
    description: str


def render(chart: Chart, path: Path) -> None:
    out: list[str] = []
    add = out.append
    add(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 {WIDTH} {HEIGHT}" '
        f'style="max-width: {WIDTH}px; background-color: white;" role="img" '
        f'aria-labelledby="chart-title chart-desc">'
    )
    add(f'<title id="chart-title">{escape(chart.title)}</title>')
    add(f'<desc id="chart-desc">{escape(chart.description)}</desc>')
    add(f"<style>text{{font-family:{FONT};}} .num{{font-variant-numeric:tabular-nums;}}</style>")
    add(f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#ffffff"/>')

    add(text(36, 50, chart.title, size=21, weight=600))
    for i, line in enumerate(chart.subtitle):
        add(text(36, 78 + 19 * i, line, size=13.5, fill=INK_2))

    # Left: the confusion matrix.
    top = 78 + 19 * len(chart.subtitle) + 34
    add(text(36, top, "Confusion matrix", size=15, weight=600))
    x0, y0, cw, ch, gap = 176, top + 54, 188, 112, 2
    add(text(x0 - 14, top + 40, "ACTUAL", size=11, weight=600, fill=INK_3, anchor="end"))
    add(
        text(
            x0 + cw + gap / 2,
            top + 22,
            "PLATFORM'S DECISION",
            size=11,
            weight=600,
            fill=INK_3,
            anchor="middle",
        )
    )
    for c, label in enumerate(chart.columns):
        add(
            text(
                x0 + c * (cw + gap) + cw / 2, top + 40, label, size=13, weight=600, anchor="middle"
            )
        )
    for r, (label, count) in enumerate(zip(chart.rows, chart.row_counts, strict=True)):
        cy = y0 + r * (ch + gap) + ch / 2
        add(text(x0 - 14, cy - 2, label, size=13, weight=600, anchor="end"))
        add(text(x0 - 14, cy + 16, count, size=12, fill=INK_3, anchor="end", cls="num"))
    for index, cell in enumerate(chart.cells):
        r, c = divmod(index, 2)
        x, y = x0 + c * (cw + gap), y0 + r * (ch + gap)
        fill = shade(cell.share)
        ink = label_on(fill)
        add(f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="4" fill="{fill}"/>')
        add(text(x + 12, y + 22, cell.tag, size=12, weight=700, fill=ink))
        add(
            text(
                x + cw / 2,
                y + 58,
                f"{cell.count:,}",
                size=28,
                weight=600,
                fill=ink,
                anchor="middle",
                cls="num",
            )
        )
        add(text(x + cw / 2, y + 80, cell.caption, size=12, fill=ink, anchor="middle"))
        add(
            text(
                x + cw / 2, y + 97, cell.share_text, size=11.5, fill=ink, anchor="middle", cls="num"
            )
        )
    note_y = y0 + 2 * ch + gap + 26
    for i, line in enumerate(chart.matrix_note):
        add(text(36, note_y + 17 * i, line, size=12, fill=INK_3))

    # Right: the four metrics, 0-100 %.
    px0, px1 = 668, WIDTH - 36
    add(text(px0 - 52, top, "Accuracy, precision, recall and F1", size=15, weight=600))
    plot_top, base = y0 + 4, y0 + 2 * ch + gap - 4
    height = base - plot_top
    for tick in (0, 25, 50, 75, 100):
        y = base - height * tick / 100
        add(
            f'<line x1="{px0}" y1="{y:g}" x2="{px1}" y2="{y:g}" '
            f'stroke="{AXIS if tick == 0 else GRID}" stroke-width="1"/>'
        )
        add(text(px0 - 10, y + 4, f"{tick}%", size=12, fill=INK_3, anchor="end", cls="num"))
    names = (
        ("accuracy", "Accuracy"),
        ("precision", "Precision"),
        ("recall", "Recall"),
        ("f1", "F1"),
    )
    band = (px1 - px0) / len(names)
    for i, (key, name) in enumerate(names):
        metric = chart.metrics[key]
        value = metric["value"] or 0.0
        cx = px0 + band * (i + 0.5)
        y = base - height * value
        add(top_rounded_bar(cx - 12, y, 24, base))
        add(text(cx, y - 9, pct(metric["value"]), size=14, weight=600, anchor="middle", cls="num"))
        add(text(cx, base + 22, name, size=13, weight=600, anchor="middle"))
        fraction = f"{metric['numerator']:,} / {metric['denominator']:,}"
        add(text(cx, base + 40, fraction, size=11.5, fill=INK_3, anchor="middle", cls="num"))

    footer_top = HEIGHT - 26 - 19 * len(chart.footer)
    add(
        f'<line x1="36" y1="{footer_top - 6}" x2="{WIDTH - 36}" y2="{footer_top - 6}" '
        f'stroke="{GRID}" stroke-width="1"/>'
    )
    for i, line in enumerate(chart.footer):
        add(text(36, footer_top + 16 + 19 * i, line, size=12, fill=INK_2))
    add("</svg>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def plural(count: int, word: str) -> str:
    return f"{count:,} {word}{'' if count == 1 else 's'}"


def summary(task: str, k: dict[str, int], m: dict[str, Any]) -> str:
    return (
        f"{task}. Confusion matrix: TP {k['tp']}, FP {k['fp']}, FN {k['fn']}, TN {k['tn']}. "
        f"Accuracy {pct(m['accuracy']['value'])}, precision {pct(m['precision']['value'])}, "
        f"recall {pct(m['recall']['value'])}, F1 {pct(m['f1']['value'])}."
    )


def attendance_chart(result: dict[str, Any], evaluated_on: str) -> Chart:
    k, m, d = result["counts"], result["metrics"], result["dataset"]
    t, checks = result["policy"], result["held_out_checks"]
    pos, neg = k["positives"], k["negatives"]
    wrong, strangers = k["fp_student_marked_as_another"], k["fp_stranger_marked"]
    review = result["not_marked_breakdown"].get("review", 0)
    roster = d["enrolled_students"]
    return Chart(
        title="Attendance: face recognition, evaluated on held-out faces",
        subtitle=[
            "Positive = a photo of an enrolled student; it counts as correct (TP) only when "
            "the system marks that student present.",
            "Negative = a photo of a stranger who is not on the roster. One decision per face "
            f"image, against a {roster}-student roster.",
        ],
        rows=("Enrolled student", "Stranger"),
        row_counts=(plural(pos, "photo"), plural(neg, "photo")),
        columns=("Marked present", "Not marked"),
        cells=(
            Cell(
                "TP",
                k["tp"],
                "the right student marked",
                frac(k["tp"], pos),
                f"{pct(frac(k['tp'], pos))} of enrolled photos",
            ),
            Cell(
                "FN",
                k["fn"],
                "not marked",
                frac(k["fn"], pos),
                f"{pct(frac(k['fn'], pos))} of enrolled photos",
            ),
            Cell(
                "FP",
                k["fp"],
                f"{strangers} of {neg:,} strangers marked",
                frac(strangers, neg),
                f"+ {plural(wrong, 'student')} marked as another",
            ),
            Cell(
                "TN",
                k["tn"],
                "not marked",
                frac(k["tn"], neg),
                f"{pct(frac(k['tn'], neg))} of stranger photos",
            ),
        ),
        matrix_note=[
            "Shade = share of the actual row. FP also counts an enrolled student marked",
            f"as someone else ({wrong} here); recall counts those as misses too. Of the "
            f"{k['fn']} FN,",
            f"{review} were offered to the instructor as suggestions (never marked automatically).",
        ],
        metrics=m,
        footer=[
            f"Dataset: VGGFace2 test split (public benchmark; its {checks['test_identities']} "
            "identities are not in the model's training data). "
            f"{roster} enrolled with {d['enrollment_photos_each']} photos each.",
            f"n = {k['n']:,} face images: {pos:,} positives ({d['probes_per_student']} unseen "
            f"photos per student) and {neg:,} negatives ({d['probes_per_stranger']} photo per "
            f"stranger). Seed {result['seed']}.",
            f"Threshold (live defaults): accept \u2265 {t['accept']:.2f} with margin "
            f"{t['margin']:.2f}, two-photo agreement, auto-mark \u2265 "
            f"{t['auto_mark_level']:.2f}; {t['review']:.2f}\u2013{t['accept']:.2f} = "
            "suggestion only.",
            "Model: MTCNN + InceptionResnetV1 (stock VGGFace2), model_version "
            f"{result['model']['model_version'][:12]}. Per image, without the 3-in-10-s "
            f"confirmation. Run {evaluated_on}.",
        ],
        description=summary(
            f"Attendance face recognition on {k['n']:,} held-out VGGFace2 face images", k, m
        ),
    )


def proctoring_chart(result: dict[str, Any], evaluated_on: str) -> Chart:
    k, m, model = result["counts"], result["metrics"], result["model"]
    pos, neg = k["positives"], k["negatives"]
    return Chart(
        title="Proctoring: phone detection, evaluated on a public benchmark",
        subtitle=[
            "Positive = a cell phone is visible in the image (cheating behaviour: a phone). "
            "Counted per image, not per event:",
            "this measures the detector behind the platform's phone check. Negative = no phone "
            "in the image.",
        ],
        rows=("Phone in image", "No phone"),
        row_counts=(plural(pos, "image"), plural(neg, "image")),
        columns=("Phone flagged", "Not flagged"),
        cells=(
            Cell(
                "TP",
                k["tp"],
                "phone found",
                frac(k["tp"], pos),
                f"{pct(frac(k['tp'], pos))} of phone images",
            ),
            Cell(
                "FN",
                k["fn"],
                "phone missed",
                frac(k["fn"], pos),
                f"{pct(frac(k['fn'], pos))} of phone images",
            ),
            Cell(
                "FP",
                k["fp"],
                "phone reported, none there",
                frac(k["fp"], neg),
                f"{pct(frac(k['fp'], neg))} of phone-free images",
            ),
            Cell(
                "TN",
                k["tn"],
                "correctly quiet",
                frac(k["tn"], neg),
                f"{pct(frac(k['tn'], neg))} of phone-free images",
            ),
        ),
        matrix_note=[
            "Shade = share of the actual row. Phones are rare in COCO, so accuracy mostly",
            "reflects the TN cell: read precision and recall. The face-not-visible and",
            "extra-person checks work per seat over time; still images cannot measure them.",
        ],
        metrics=m,
        footer=[
            "Dataset: COCO val2017 (generic public benchmark, not exam-room footage). "
            "Ground truth = COCO's 'cell phone' annotations.",
            f"n = {k['n']:,} images (all of val2017, no sampling): {pos:,} positives "
            f"(at least one phone), {neg:,} negatives.",
            f"Threshold (live default): phone confidence \u2265 {model['phone_confidence']:.2f} "
            f"at {model['image_size']} px. In an exam the phone must also stay in a seat zone "
            "for 3 s (not simulated).",
            f"Model: YOLO11n, stock COCO weights (sha256 {model['weights_sha256'][:12]}). "
            f"Not trained on val2017; Ultralytics validates on it. Run {evaluated_on}.",
        ],
        description=summary(f"Proctoring phone detection on {k['n']:,} COCO val2017 images", k, m),
    )


# --------------------------------------------------------------------------- main


def save(results: Path, name: str, result: dict[str, Any]) -> None:
    results.mkdir(parents=True, exist_ok=True)
    rows = result.pop("_rows")
    with (results / f"{name}_predictions.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    text_out = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    (results / f"{name}_metrics.json").write_text(text_out, encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--vggface2", type=Path, help="folder with test/ and meta/ (VGGFace2)")
    parser.add_argument(
        "--coco", type=Path, help="folder with val2017/ and annotations/ (COCO 2017)"
    )
    parser.add_argument("--lfw", type=Path, help="lfw_funneled folder, for the name-overlap check")
    parser.add_argument("--yolo-weights", type=Path, default=MARSAD / "ML" / "yolo11n.pt")
    parser.add_argument("--only", choices=("attendance", "proctoring"))
    parser.add_argument(
        "--date", default=date.today().isoformat(), help="the run date in the footer"
    )
    parser.add_argument("--render-only", action="store_true", help="redraw from the saved metrics")
    parser.add_argument("--results", type=Path, default=RESULTS, help="predictions and metrics")
    parser.add_argument("--charts", type=Path, default=DOCS, help="the SVGs go under here")
    args = parser.parse_args()

    live = live_configuration()
    # The inference worker loads the embedder first, which sets torch to INFERENCE_TORCH_THREADS
    # for both models; pin it here too, so YOLO runs the same way with or without the embedder.
    torch.set_num_threads(TORCH_THREADS)
    wanted = (args.only,) if args.only else ("attendance", "proctoring")
    if not args.render_only:
        settings = check_against_backend(live)
        models = ModelLoader(
            face_detector=live.faces,
            embedder=EmbedderConfig(source="vggface2", torch_threads=TORCH_THREADS),
            object_detector=ObjectDetectorConfig(
                weights=str(args.yolo_weights),
                image_size=live.objects.image_size,
                person_confidence=live.objects.person_confidence,
                phone_confidence=live.objects.phone_confidence,
            ),
            batch_layout=BatchLayoutConfig(multi_face_channels_last=live.multi_face_channels_last),
        )
        common = {
            "seed": SEED,
            "evaluated_on": args.date,
            "script": SCRIPT,
            "libraries": versions(),
        }
        if "attendance" in wanted:
            if args.vggface2 is None:
                parser.error("--vggface2 is required")
            result = run_attendance(Vggface2(args.vggface2), models, live, args.lfw)
            policy = {
                "accept": live.matching.accept,
                "review": live.matching.review,
                "margin": live.matching.margin,
                "combine": live.matching.combine,
                "two_photo_agreement": live.agreement.enabled,
                "auto_mark_level": live.auto_mark.level,
                "enroll_consistency": ENROLL_CONSISTENCY,
                "mtcnn": {
                    "margin": live.faces.margin,
                    "min_face_size": live.faces.min_face_size,
                    "min_probability": live.faces.min_probability,
                },
                "confirm_k_applied": False,
            }
            save(
                args.results,
                "attendance",
                {**common, "policy": policy, "backend_defaults_checked": settings, **result},
            )
        if "proctoring" in wanted:
            if args.coco is None:
                parser.error("--coco is required")
            result = run_proctoring(args.coco, models, live, args.yolo_weights)
            save(
                args.results,
                "proctoring",
                {**common, "backend_defaults_checked": settings, **result},
            )

    drawers = {"attendance": attendance_chart, "proctoring": proctoring_chart}
    for name in wanted:
        saved = json.loads((args.results / f"{name}_metrics.json").read_text(encoding="utf-8"))
        render(drawers[name](saved, saved["evaluated_on"]), args.charts / CHARTS[name])
        shown = ", ".join(f"{key} {pct(value['value'])}" for key, value in saved["metrics"].items())
        print(f"{name}: {saved['counts']} -> {shown}")


if __name__ == "__main__":
    main()
