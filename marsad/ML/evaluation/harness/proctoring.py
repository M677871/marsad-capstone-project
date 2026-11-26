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
    """The proctoring options under test."""

    exclusive_seats: bool = SeatConfig.exclusive
    clear_after: float | None = WatcherConfig.clear_after
    min_track_hits: int = TrackerConfig.min_hits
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
    start: float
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
        import cv2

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
            for track in tracks:
                student = track_ids.setdefault(track.track_id, uuid.uuid4())
                seats.anchor(student, track.box, now=now)
            continue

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
