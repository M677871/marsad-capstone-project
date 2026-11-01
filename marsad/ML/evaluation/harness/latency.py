"""What one frame costs on this CPU, stage by stage.

Frames are built from real LFW photographs, like `measure_proctoring_throughput.py` builds them:

* **lecture**: one face centred on 640x480, the way the end-to-end fake camera shows a student;
* **hall-N**: N faces in rows on 1280x720, the way a room camera sees an exam hall.

Each stage is timed on its own (MTCNN detection, embedding every detected face, YOLO), then the
three request paths are reported as sums of their stages:

* attendance frame        = detect + embed
* exam, pre-attendance    = detect + embed + YOLO
* exam, monitoring        = detect + YOLO (the checks need to know a face is there, not whose)

Timings are the median and 95th percentile of `runs` calls after `warmup` calls, with torch
limited to the platform's default thread count (`INFERENCE_TORCH_THREADS`, 2), because that is
what the API runs with.
"""

from __future__ import annotations

import statistics
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from harness.lfw import lfw_dir


def _timed(fn: Callable[[], object], *, warmup: int, runs: int) -> dict[str, float]:
    for _ in range(warmup):
        fn()
    samples = []
    for _ in range(runs):
        started = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - started) * 1000)
    samples.sort()
    return {
        "p50_ms": round(statistics.median(samples), 1),
        "p95_ms": round(samples[min(len(samples) - 1, int(0.95 * len(samples)))], 1),
    }


def lecture_frame(photo: Path) -> Image.Image:
    """One face on 640x480, sized like the e2e fake camera (frontend/e2e/make_y4m.py)."""
    with Image.open(photo) as handle:
        image = handle.convert("RGB")
    image = image.resize((int(image.width * 400 / image.height), 400), Image.LANCZOS)
    canvas = Image.new("RGB", (640, 480), (32, 32, 32))
    canvas.paste(image, ((640 - image.width) // 2, (480 - image.height) // 2))
    return canvas


def hall_frame(photos: list[Path], seats: int) -> Image.Image:
    """`seats` faces in rows on 1280x720 (measure_proctoring_throughput.room_frame)."""
    width, height = 1280, 720
    canvas = Image.new("RGB", (width, height), (38, 40, 44))
    columns = max(1, int(np.ceil(np.sqrt(seats))))
    rows = max(1, int(np.ceil(seats / columns)))
    cell_w, cell_h = width // columns, height // rows
    face = max(60, min(cell_w, cell_h) - 20)
    for index in range(seats):
        with Image.open(photos[index % len(photos)]) as handle:
            photo = handle.convert("RGB").resize((face, face), Image.LANCZOS)
        column, row = index % columns, index // columns
        canvas.paste(photo, (column * cell_w + (cell_w - face) // 2, row * cell_h + (cell_h - face) // 2))
    return canvas


def measure(
    *,
    detector: object,
    embed_faces: Callable[[Image.Image, list[object]], object],
    objects: object | None,
    threads: int,
    warmup: int = 3,
    runs: int = 15,
    seats: tuple[int, ...] = (4, 9, 16),
) -> dict[str, object]:
    """`embed_faces` takes the frame and the detector's faces in it, and embeds them (the pipeline
    under test; an aligning pipeline needs the frame)."""
    torch.set_num_threads(threads)
    root = lfw_dir()
    photos = sorted(
        path for person in sorted(root.iterdir())[:40] if person.is_dir() for path in sorted(person.glob("*.jpg"))[:1]
    )
    frames = {"lecture": lecture_frame(photos[0])}
    frames.update({f"hall-{n}": hall_frame(photos, n) for n in seats})

    out: dict[str, object] = {"torch_threads": threads, "runs": runs, "warmup": warmup, "frames": {}}
    for name, frame in frames.items():
        faces = detector.detect(frame)  # type: ignore[attr-defined]
        row: dict[str, object] = {"faces_found": len(faces)}
        row["detect"] = _timed(lambda f=frame: detector.detect(f), warmup=warmup, runs=runs)  # type: ignore[attr-defined]
        row["embed"] = (
            _timed(lambda fr=frame, f=faces: embed_faces(fr, f), warmup=warmup, runs=runs)
            if faces
            else {"p50_ms": 0.0, "p95_ms": 0.0}
        )
        if objects is not None:
            row["yolo"] = _timed(lambda f=frame: objects.detect(f), warmup=warmup, runs=runs)  # type: ignore[attr-defined]
        detect, embed = row["detect"]["p50_ms"], row["embed"]["p50_ms"]  # type: ignore[index]
        yolo = row["yolo"]["p50_ms"] if objects is not None else 0.0  # type: ignore[index]
        row["attendance_frame_ms"] = round(detect + embed, 1)
        if objects is not None:
            row["exam_pre_attendance_ms"] = round(detect + embed + yolo, 1)
            row["exam_monitoring_ms"] = round(detect + yolo, 1)
            row["exam_monitoring_fps"] = round(1000 / (detect + yolo), 2)
        out["frames"][name] = row  # type: ignore[index]
    return out
