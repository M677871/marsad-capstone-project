"""Proctoring: what is happening in each seat of an exam hall (spec §4.5, decision D1).

Recognition anchors each arriving student's seat; the checks then ask about that seat: is a face
visible in it, is more than one person in it, is a phone in it. A condition that holds long enough
becomes an event, which is a flag for an instructor to confirm or dismiss, never a verdict.

Layers (docs/ML_ARCHITECTURE.md):

| Layer | Holds |
|---|---|
| `config/` | the object detector's settings, the durations, the seat geometry, the tracker |
| `domain/` | event types, box geometry, detections, observations, watcher outcomes, the scene |
| `contracts/` | the role a model plays: `ObjectDetector` |
| `rules/` | the per-seat checks, one seat's conditions, which box a face anchors, tracks |
| `tracking/` | seat zones, the person tracker, the watcher: state over time, per exam and camera |
| `pipelines/` | faces + objects from one frame, composed |
| `infrastructure/` | the only code that imports Ultralytics: the YOLO adapter |
"""
