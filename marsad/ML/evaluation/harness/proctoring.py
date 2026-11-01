"""Proctoring evaluation on labelled clips: event-level precision, recall, false alerts per hour.

**There is no labelled proctoring footage in the repository.** This module is ready for it: point
`proctoring_benchmark.py` at a manifest and it runs the platform's proctoring logic over every
clip and scores the events it raises against the labels.

The manifest (JSON; paths are relative to the manifest file):

    {
      "clips": [
        {
          "video": "hall_01.mp4",            # or  "frames": "hall_01/"  (JPEG/PNG files, sorted)
          "frame_rate": 10,                  # frames folders only: seconds = index / frame_rate
          "anchor_seconds": 10,              # seats are taken from the people seen in this opening
          "events": [
            {"type": "phone_detected",   "start": 12.0, "end": 20.5},
            {"type": "multiple_persons", "start": 40.0, "end": 52.0},
            {"type": "face_not_visible", "start": 70.0, "end": 100.0}
          ]
        }
      ]
    }

**Seats.** The platform anchors a seat when it *recognises* a student during pre-attendance. A
labelled clip has no enrolled students, so the opening `anchor_seconds` stand in for
pre-attendance: every person box seen then becomes an anonymous seat. After that, each processed
frame goes through the same per-seat checks the API runs (`features/proctoring/live.py`,
`_watch_seats`) and the same `ProctoringWatcher` with the platform's durations.

**Scoring.** A raised event matches a labelled event of the same type when it starts inside the
labelled interval, widened by `tolerance` seconds on each side; each label matches at most one
event. Unmatched raised events are false alerts; unmatched labels are misses. False alerts per
hour divide by the monitored duration (after the anchor period).

Frames are read at `process_fps` using the video's own timestamps, never the wall clock, so a run
is reproducible.

**Options.** `Options` switches on the proctoring options in `mrsad_ml` (exclusive seats, the
watcher's `clear_after`, track confirmation) and one the platform does not have (running the
object detector on every Nth frame only). All off is exactly the platform.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from PIL import Image

from mrsad_ml import (
    ALL_TYPES,
    Durations,
    PersonTracker,
    ProctoringWatcher,
    SeatConfig,
    SeatMap,
    TrackerConfig,
    WatcherConfig,
    confirmed_people,
    seat_keys,
    seat_observations,
)


@dataclass(frozen=True)
class Options:
    """The proctoring options under test. The defaults are the platform."""

    exclusive_seats: bool = SeatConfig.exclusive
    clear_after: float | None = WatcherConfig.clear_after
    min_track_hits: int = TrackerConfig.min_hits
    #: Not a platform option: run the object detector on every Nth processed frame and reuse its
    #: result in between (experiment P-SKIP).
    object_interval: int = 1


@dataclass(frozen=True)
class Label:
    type: str
    start: float
    end: float


@dataclass(frozen=True)
class Clip:
    name: str
    frames: Callable[[float], Iterator[tuple[float, Image.Image]]]
    anchor_seconds: float
    labels: tuple[Label, ...]


@dataclass
class Raised:
    type: str
    #: When the condition began (what the platform stores as the event's timestamp).
    start: float
    #: When the alert went out: start + how long the condition had to hold.
    alerted: float
    end: float | None = None
    confidence: float = 0.0
    seat: str | None = None


@dataclass
class ClipResult:
    name: str
    monitored_seconds: float
    frames_processed: int
    seats: int
    raised: list[Raised] = field(default_factory=list)
    matched: list[tuple[str, float, float]] = field(default_factory=list)
    false_alerts: list[Raised] = field(default_factory=list)
    missed: list[Label] = field(default_factory=list)


def _video_frames(path: Path) -> Callable[[float], Iterator[tuple[float, Image.Image]]]:
    def read(process_fps: float) -> Iterator[tuple[float, Image.Image]]:
        import cv2  # Ultralytics depends on OpenCV, so it is in the backend's venv

        capture = cv2.VideoCapture(str(path))
        if not capture.isOpened():
            raise SystemExit(f"cannot open {path}")
        next_time = 0.0
        try:
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                seconds = capture.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
                if seconds + 1e-6 < next_time:
                    continue
                next_time = seconds + 1.0 / process_fps
                yield seconds, Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        finally:
            capture.release()

    return read


def _folder_frames(folder: Path, frame_rate: float) -> Callable[[float], Iterator[tuple[float, Image.Image]]]:
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})

    def read(process_fps: float) -> Iterator[tuple[float, Image.Image]]:
        next_time = 0.0
        for index, path in enumerate(files):
            seconds = index / frame_rate
            if seconds + 1e-6 < next_time:
                continue
            next_time = seconds + 1.0 / process_fps
            with Image.open(path) as handle:
                yield seconds, handle.convert("RGB")

    return read


def load_manifest(path: Path) -> list[Clip]:
    data = json.loads(path.read_text(encoding="utf-8"))
    clips = []
    for entry in data["clips"]:
        if "video" in entry:
            source = path.parent / entry["video"]
            frames = _video_frames(source)
        else:
            source = path.parent / entry["frames"]
            frames = _folder_frames(source, float(entry.get("frame_rate", 5)))
        labels = tuple(Label(e["type"], float(e["start"]), float(e["end"])) for e in entry.get("events", []))
        unknown = {label.type for label in labels} - set(ALL_TYPES)
        if unknown:
            raise SystemExit(f"{source}: unknown event types {sorted(unknown)}; use {list(ALL_TYPES)}")
        clips.append(Clip(source.name, frames, float(entry.get("anchor_seconds", 10)), labels))
    return clips


def run_clip(
    clip: Clip,
    *,
    face_boxes: Callable[[Image.Image], list[tuple[float, float, float, float]]],
    scene: Callable[[Image.Image], tuple[list[tuple[tuple[float, float, float, float], float]], list[tuple[tuple[float, float, float, float], float]]]],
    durations: Durations,
    process_fps: float,
    options: Options | None = None,
) -> ClipResult:
    """One clip through the platform's seat checks and watcher; returns what it raised."""
    options = options or Options()
    epoch = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
    seats = SeatMap(camera_id=clip.name)
    tracker = PersonTracker()
    watcher = ProctoringWatcher(durations, clear_after=options.clear_after)
    raised: dict[tuple[str | None, str], Raised] = {}
    events: list[Raised] = []
    track_ids: dict[int, uuid.UUID] = {}
    frames = 0
    last = 0.0
    objects: tuple[list[tuple[tuple[float, float, float, float], float]], list[tuple[tuple[float, float, float, float], float]]] | None = None

    for seconds, image in clip.frames(process_fps):
        frames += 1
        last = seconds
        now = epoch + timedelta(seconds=seconds)
        faces = face_boxes(image)
        if objects is None or (frames - 1) % options.object_interval == 0:
            objects = scene(image)
        people, phones = objects
        person_boxes = [box for box, _ in people]
        tracks = tracker.update(person_boxes, now=now)
        people = confirmed_people(people, tracks, min_hits=options.min_track_hits)

        if seconds < clip.anchor_seconds:
            # Stand-in for pre-attendance: every person seen now gets a seat of their own.
            for track in tracks:
                student = track_ids.setdefault(track.track_id, uuid.uuid4())
                seats.anchor(student, track.box, now=now)
            continue

        # The per-seat checks: the very function the API's `_watch_seats` calls.
        observations = seat_observations(
            seats, faces=faces, people=people, phones=phones, exclusive=options.exclusive_seats
        )

        outcome = watcher.observe(observations, now=now, evaluated=seat_keys(seats))
        for opened in outcome.opened:
            started = (opened.started_at - epoch).total_seconds()
            item = Raised(
                type=opened.event_type,
                start=started,
                alerted=started + opened.held_seconds,
                confidence=opened.confidence,
                seat=str(opened.student_id) if opened.student_id else None,
            )
            raised[(item.seat, item.type)] = item
            events.append(item)
        for closed in outcome.closed:
            key = (str(closed.student_id) if closed.student_id else None, closed.event_type)
            if key in raised:
                raised[key].end = (closed.ended_at - epoch).total_seconds()
    for closed in watcher.close_all(now=epoch + timedelta(seconds=last)):
        key = (str(closed.student_id) if closed.student_id else None, closed.event_type)
        if key in raised and raised[key].end is None:
            raised[key].end = (closed.ended_at - epoch).total_seconds()

    return ClipResult(
        name=clip.name,
        monitored_seconds=max(0.0, last - clip.anchor_seconds),
        frames_processed=frames,
        seats=len(seats.zones),
        raised=events,
    )


def score(result: ClipResult, labels: tuple[Label, ...], *, tolerance: float) -> ClipResult:
    unmatched = list(labels)
    for event in sorted(result.raised, key=lambda e: e.start):
        hit = next(
            (
                label
                for label in unmatched
                if label.type == event.type and label.start - tolerance <= event.start <= label.end + tolerance
            ),
            None,
        )
        if hit is None:
            result.false_alerts.append(event)
        else:
            unmatched.remove(hit)
            result.matched.append((event.type, hit.start, event.alerted - hit.start))
    result.missed = unmatched
    return result


def summarise(results: list[ClipResult]) -> dict[str, object]:
    hours = sum(r.monitored_seconds for r in results) / 3600
    per_type: dict[str, dict[str, float | int | None]] = {}
    for kind in ALL_TYPES:
        tp = sum(1 for r in results for m in r.matched if m[0] == kind)
        fp = sum(1 for r in results for e in r.false_alerts if e.type == kind)
        fn = sum(1 for r in results for m in r.missed if m.type == kind)
        delays = [m[2] for r in results for m in r.matched if m[0] == kind]
        per_type[kind] = {
            "labelled": tp + fn,
            "raised": tp + fp,
            "true_positives": tp,
            "false_alerts": fp,
            "missed": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "false_alerts_per_hour": fp / hours if hours else None,
            "median_seconds_from_label_start_to_alert": sorted(delays)[len(delays) // 2] if delays else None,
        }
    tp = sum(len(r.matched) for r in results)
    fp = sum(len(r.false_alerts) for r in results)
    fn = sum(len(r.missed) for r in results)
    return {
        "clips": len(results),
        "monitored_hours": round(hours, 4),
        "frames_processed": sum(r.frames_processed for r in results),
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "false_alerts_per_hour": fp / hours if hours else None,
        "per_type": per_type,
        "per_clip": [
            {
                "clip": r.name,
                "seats": r.seats,
                "raised": [asdict(e) for e in r.raised],
                "missed": [asdict(m) for m in r.missed],
            }
            for r in results
        ],
    }
