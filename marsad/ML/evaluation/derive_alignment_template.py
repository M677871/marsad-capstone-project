"""Derive the five-point alignment template from where MTCNN's landmarks sit in the platform crop.

    cd marsad/ML
    python evaluation/derive_alignment_template.py --out ../docs/ml_pipeline_results.json

The platform crops MTCNN's box plus a margin and resizes it to 160x160, with no rotation (the
same framing the VGGFace2 model was trained on). A similarity alignment can keep that framing and
remove only what varies from face to face — tilt, scale, offset — by mapping each face's five
landmarks onto their *average* position in the platform crop. This script measures that average.

It reads LFW photographs that the recognition benchmark never uses (people with exactly two or
three photographs; the benchmark takes people with four or more, and single-photo strangers), so
the template is not fitted to the images it is then judged on. The result is printed, merged into
the results file, and copied by hand into `mrsad_ml/alignment/similarity.py` (`MTCNN_TEMPLATE`).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from harness.lfw import lfw_dir  # noqa: E402
from mrsad_ml import MtcnnFaceDetector  # noqa: E402
from mrsad_ml.config import IMAGE_SIZE, FaceDetectorConfig  # noqa: E402


def crop_coordinates(
    box: tuple[float, float, float, float], points: tuple[tuple[float, float], ...], width: int, height: int, margin: int
) -> np.ndarray:
    """The landmarks in the 160x160 crop's pixels, computed as facenet-pytorch's `extract_face` crops."""
    x1, y1, x2, y2 = box
    margin_x = margin * (x2 - x1) / (IMAGE_SIZE - margin)
    margin_y = margin * (y2 - y1) / (IMAGE_SIZE - margin)
    left = int(max(x1 - margin_x / 2, 0))
    top = int(max(y1 - margin_y / 2, 0))
    right = int(min(x2 + margin_x / 2, width))
    bottom = int(min(y2 + margin_y / 2, height))
    xy = np.asarray(points, dtype=np.float64)
    return np.stack(
        [(xy[:, 0] - left) * IMAGE_SIZE / (right - left), (xy[:, 1] - top) * IMAGE_SIZE / (bottom - top)], axis=1
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, default=1000, help="photographs to read (one per person)")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    root = lfw_dir()
    folders = sorted(p for p in root.iterdir() if p.is_dir())
    chosen = []
    for folder in folders:
        files = sorted(folder.glob("*.jpg"))
        if 2 <= len(files) <= 3:
            chosen.append(files[0])
    chosen = chosen[: args.limit]

    config = FaceDetectorConfig()
    detector = MtcnnFaceDetector.from_config(config)
    layouts = []
    clipped = 0
    for path in chosen:
        with Image.open(path) as handle:
            rgb = handle.convert("RGB")
        faces = detector.detect(rgb)
        if len(faces) != 1 or faces[0].landmarks is None:
            continue  # the subject must be unambiguous
        face = faces[0]
        x1, y1, x2, y2 = face.box
        if x1 < 0 or y1 < 0 or x2 > rgb.width or y2 > rgb.height:
            clipped += 1  # a crop clipped at the border would skew the average
            continue
        layouts.append(crop_coordinates(face.box, face.landmarks, rgb.width, rgb.height, config.margin))

    stacked = np.stack(layouts)
    template = stacked.mean(axis=0)
    spread = stacked.std(axis=0)
    result = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "photographs_read": len(chosen),
        "faces_used": len(layouts),
        "skipped_at_border": clipped,
        "margin": config.margin,
        "template": [[round(float(x), 4), round(float(y), 4)] for x, y in template],
        "std": [[round(float(x), 3), round(float(y), 3)] for x, y in spread],
    }
    print(json.dumps(result, indent=1))
    if args.out:
        existing = json.loads(args.out.read_text(encoding="utf-8")) if args.out.is_file() else {}
        existing["alignment-template"] = result
        args.out.write_text(json.dumps(existing, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
