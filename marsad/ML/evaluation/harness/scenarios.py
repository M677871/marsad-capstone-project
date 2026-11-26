from __future__ import annotations

import json
import shutil
from pathlib import Path

FPS = 2
ANCHOR_SECONDS = 10

NORMAL = "frame_a.jpg"
PHONE = "frame_a_phone.jpg"
SECOND = "frame_a_second_person.jpg"
HIDDEN = "frame_a_face_hidden.jpg"
EMPTY = "frame_empty.jpg"
PHONE_NO_SEAT = "frame_phone_no_seat.jpg"


def _flicker(total: int, every: float, frame: str) -> list[tuple[float, str]]:
    steps: list[tuple[float, str]] = []
    elapsed = 0.0
    while elapsed < total:
        steps.append((1 / FPS, frame))
        steps.append((every - 1 / FPS, NORMAL))
        elapsed += every
    return steps


SCENARIOS: dict[str, tuple[str, list[tuple[float, str]], list[tuple[str, float, float]]]] = {
    "steady": ("a student writing quietly for two minutes", [(130, NORMAL)], []),
    "phone_held": (
        "a phone in the seat for 12 s",
        [(30, NORMAL), (12, PHONE), (30, NORMAL)],
        [("phone_detected", 30, 42)],
    ),
    "second_person": (
        "a second person leaning into the seat for 15 s",
        [(30, NORMAL), (15, SECOND), (30, NORMAL)],
        [("multiple_persons", 30, 45)],
    ),
    "face_hidden": (
        "the face hidden behind a held phone for 40 s",
        [(30, NORMAL), (40, HIDDEN), (30, NORMAL)],
        [("face_not_visible", 30, 70), ("phone_detected", 30, 70)],
    ),
    "left_seat": (
        "the student leaves the seat for 30 s (no event type exists for it)",
        [(30, NORMAL), (30, EMPTY), (30, NORMAL)],
        [],
    ),
    "phone_no_seat": (
        "a phone away from every seat for 12 s",
        [(30, NORMAL), (12, PHONE_NO_SEAT), (30, NORMAL)],
        [("phone_detected", 30, 42)],
    ),
    "isolated_detections": (
        "a phone in single isolated frames, one every 4 s for 40 s (a flickering false detection)",
        [(30, NORMAL), *_flicker(40, 4.0, PHONE), (30, NORMAL)],
        [],
    ),
}


def build(inputs: Path, out_dir: Path, names: list[str] | None = None) -> Path:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    clips = []
    for name in names or list(SCENARIOS):
        _, script, expected = SCENARIOS[name]
        folder = out_dir / name
        folder.mkdir(parents=True)
        index = 0
        for seconds, frame in script:
            for _ in range(round(seconds * FPS)):
                shutil.copyfile(inputs / frame, folder / f"{index:05d}.jpg")
                index += 1
        clips.append(
            {
                "frames": name,
                "frame_rate": FPS,
                "anchor_seconds": ANCHOR_SECONDS,
                "split": "test",
                "participant": "fixture",
                "events": [{"type": t, "start": s, "end": e} for t, s, e in expected],
            }
        )
    manifest = out_dir / "manifest.json"
    manifest.write_text(json.dumps({"clips": clips}, indent=1), encoding="utf-8")
    return manifest
