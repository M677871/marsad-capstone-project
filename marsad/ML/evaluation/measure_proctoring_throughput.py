"""How fast can one CPU watch an exam hall? (Phase 8 exit criterion.)

Phase 6 measured **7.1 frames/s with a single face**. A room camera is a different problem: one
frame holds a dozen faces and a dozen bodies, MTCNN's cost grows with the number of faces, and
YOLO is added on top. Carrying the single-face number over would have been wishful, so this
measures the real thing.

Frames are built from real LFW photographs arranged in rows, like a hall seen from the front,
at a resolution a room camera actually produces. Both halves of an exam are measured, because
they cost very different amounts:

* **pre-attendance** — detect faces, embed every one, and run YOLO. The expensive half.
* **monitoring** — detect faces (the checks only need to know a face is *there*), and run YOLO.
  No embedding, which is what makes it affordable.

    python evaluation/measure_proctoring_throughput.py --seats 1,4,9,16 --threads 4

It writes nothing and trains nothing.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mrsad_ml import FaceEmbedder  # noqa: E402
from mrsad_ml import MtcnnFaceDetector as FaceDetector  # noqa: E402
from mrsad_ml import YoloObjectDetector as ObjectDetector  # noqa: E402
from mrsad_ml import stack_faces as stack  # noqa: E402

LFW = Path.home() / "scikit_learn_data" / "lfw_home" / "lfw_funneled"
WIDTH, HEIGHT = 1280, 720


@dataclass
class Measurement:
    seats: int
    faces_found: int
    people_found: int
    pre_attendance_fps: float
    pre_attendance_ms: float
    monitoring_fps: float
    monitoring_ms: float


def room_frame(photos: list[Path], seats: int) -> Image.Image:
    """A hall seen from the front: `seats` faces in rows, on a 1280x720 frame."""
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (38, 40, 44))
    columns = max(1, int(np.ceil(np.sqrt(seats))))
    rows = max(1, int(np.ceil(seats / columns)))
    cell_w, cell_h = WIDTH // columns, HEIGHT // rows
    # A face big enough for MTCNN's minimum, shrinking as the room fills — which is exactly what
    # happens with a real camera at the front of a hall.
    face = max(60, min(cell_w, cell_h) - 20)

    for index in range(seats):
        with Image.open(photos[index % len(photos)]) as handle:
            photo = handle.convert("RGB").resize((face, face), Image.LANCZOS)
        column, row = index % columns, index // columns
        x = column * cell_w + (cell_w - face) // 2
        y = row * cell_h + (cell_h - face) // 2
        canvas.paste(photo, (x, y))
    return canvas


def time_it(fn, runs: int) -> tuple[float, float]:
    """Median seconds per call, and the resulting frames/s."""
    fn()  # warm up
    times = []
    for _ in range(runs):
        started = time.perf_counter()
        fn()
        times.append(time.perf_counter() - started)
    median = statistics.median(times)
    return median, 1.0 / median if median else 0.0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seats", default="1,4,9,16")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    if not LFW.is_dir():
        print(f"LFW not found at {LFW}; run the aligned evaluation once first", file=sys.stderr)
        return 2
    photos = sorted(
        path
        for person in sorted(LFW.iterdir())[:40]
        if person.is_dir()
        for path in sorted(person.glob("*.jpg"))[:1]
    )

    detector = FaceDetector()
    embedder = FaceEmbedder.stock_vggface2(torch_threads=args.threads)
    objects = ObjectDetector()

    results: list[Measurement] = []
    for seats in (int(value) for value in args.seats.split(",")):
        frame = room_frame(photos, seats)
        faces = detector.detect(frame)
        scene = objects.detect(frame)
        print(
            f"\n{seats} seats: MTCNN found {len(faces)} faces, YOLO found "
            f"{len(scene.people)} people, {len(scene.phones)} phones",
            file=sys.stderr,
        )

        def pre_attendance() -> None:
            found = detector.detect(frame)
            if found:
                embedder.embed(stack(found))
            objects.detect(frame)

        def monitoring() -> None:
            detector.detect(frame)
            objects.detect(frame)

        pre_ms, pre_fps = time_it(pre_attendance, args.runs)
        mon_ms, mon_fps = time_it(monitoring, args.runs)
        results.append(
            Measurement(
                seats=seats,
                faces_found=len(faces),
                people_found=len(scene.people),
                pre_attendance_fps=round(pre_fps, 2),
                pre_attendance_ms=round(pre_ms * 1000, 1),
                monitoring_fps=round(mon_fps, 2),
                monitoring_ms=round(mon_ms * 1000, 1),
            )
        )
        print(
            f"  pre-attendance {pre_fps:5.2f} fps ({pre_ms * 1000:6.0f} ms) | "
            f"monitoring {mon_fps:5.2f} fps ({mon_ms * 1000:6.0f} ms)",
            file=sys.stderr,
        )

    payload = {
        "resolution": f"{WIDTH}x{HEIGHT}",
        "torch_threads": args.threads,
        "runs_per_point": args.runs,
        "measurements": [asdict(m) for m in results],
    }
    print(json.dumps(payload, indent=2))
    if args.out:
        args.out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
