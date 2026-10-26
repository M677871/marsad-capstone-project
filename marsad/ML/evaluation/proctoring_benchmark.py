"""Proctoring benchmark: event precision, recall and false alerts per hour, and cost per frame.

    cd marsad/ML
    python evaluation/proctoring_benchmark.py --manifest <clips.json>      # labelled clips
    python evaluation/proctoring_benchmark.py --throughput                 # cost per frame on CPU
    python evaluation/proctoring_benchmark.py --smoke <frames dir>         # does the harness run?

**No labelled proctoring footage exists in the repository**, so there is no accuracy number yet.
The manifest format is documented in harness/proctoring.py; supply clips and the same command
gives precision, recall and false alerts per hour per event type.

`--smoke` builds a 110-second synthetic clip from composite still frames (an LFW photograph with
a phone photograph pasted in, a second person, a hidden face) whose events are known by
construction, and runs it through the harness. It proves the harness and the platform's logic
run end to end. **It is not an accuracy measurement**: five stills repeated are nothing like a
real exam hall. It copies those frames into `<--cache-dir>/smoke-clip/` (220 JPEGs), so point
`--cache-dir` at a scratch folder if the frames should not stay.

Results merge into `--out` under the key given by `--label` (default "proctoring").
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from harness import faces, proctoring  # noqa: E402
from mrsad_ml import Durations, MtcnnFaceDetector, YoloObjectDetector  # noqa: E402

#: (seconds, frame file, labels that apply) for the synthetic smoke clip, two frames a second.
SMOKE_SCRIPT = [
    (0, 10, "frame_a.jpg"),
    (10, 20, "frame_a_phone.jpg"),
    (20, 35, "frame_a.jpg"),
    (35, 50, "frame_a_second_person.jpg"),
    (50, 60, "frame_a.jpg"),
    (60, 100, "frame_a_face_hidden.jpg"),
    (100, 110, "frame_a.jpg"),
]
SMOKE_LABELS = [
    {"type": "phone_detected", "start": 10, "end": 20},
    {"type": "multiple_persons", "start": 35, "end": 50},
    {"type": "face_not_visible", "start": 60, "end": 100},
    # The hidden-face frame holds the phone photograph in front of the face: a phone too.
    {"type": "phone_detected", "start": 60, "end": 100},
]


def build_smoke_clip(source: Path, cache_dir: Path) -> Path:
    clip = cache_dir / "smoke-clip"
    if clip.exists():
        shutil.rmtree(clip)
    (clip / "frames").mkdir(parents=True)
    index = 0
    for start, end, name in SMOKE_SCRIPT:
        for _ in range((end - start) * 2):
            shutil.copyfile(source / name, clip / "frames" / f"{index:05d}.jpg")
            index += 1
    manifest = {
        "clips": [{"frames": "frames", "frame_rate": 2, "anchor_seconds": 10, "events": SMOKE_LABELS}]
    }
    (clip / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return clip / "manifest.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--smoke", type=Path, metavar="FRAMES_DIR")
    parser.add_argument("--throughput", action="store_true")
    parser.add_argument("--process-fps", type=float, default=2.0)
    parser.add_argument("--tolerance", type=float, default=5.0)
    parser.add_argument("--threads", type=int, default=2, help="torch threads (platform default 2)")
    parser.add_argument("--cache-dir", type=Path, default=faces.default_cache_dir())
    parser.add_argument("--out", type=Path)
    parser.add_argument("--label", default="proctoring")
    # The proctoring options (docs/ML_PIPELINE.md, P-*); every default is the platform's.
    parser.add_argument("--exclusive-seats", action="store_true", help="SeatConfig.exclusive")
    parser.add_argument("--clear-after", type=float, default=None, help="WatcherConfig.clear_after, seconds")
    parser.add_argument("--min-track-hits", type=int, default=1, help="TrackerConfig.min_hits")
    parser.add_argument("--min-person-size", type=float, default=0.0, help="ObjectDetectorConfig, pixels")
    parser.add_argument("--min-phone-size", type=float, default=0.0, help="ObjectDetectorConfig, pixels")
    parser.add_argument("--object-interval", type=int, default=1, help="run YOLO on every Nth frame only")
    args = parser.parse_args()

    import torch

    torch.set_num_threads(args.threads)
    detector = MtcnnFaceDetector()
    weights = HERE.parents[1] / "backend" / "yolo11n.pt"
    objects = YoloObjectDetector(
        weights if weights.is_file() else "yolo11n.pt",
        min_person_size=args.min_person_size,
        min_phone_size=args.min_phone_size,
    )
    options = proctoring.Options(
        exclusive_seats=args.exclusive_seats,
        clear_after=args.clear_after,
        min_track_hits=args.min_track_hits,
        object_interval=args.object_interval,
    )
    result: dict[str, object] = {}

    manifest = args.manifest
    if args.smoke:
        manifest = build_smoke_clip(args.smoke, args.cache_dir)
        result["note"] = "synthetic smoke clip: proves the harness runs; NOT an accuracy measurement"
    if manifest:
        clips = proctoring.load_manifest(manifest)

        def face_boxes(image):  # type: ignore[no-untyped-def]
            return [face.box for face in detector.detect(image)]

        def scene(image):  # type: ignore[no-untyped-def]
            found = objects.detect(image)
            return (
                [(d.box, d.confidence) for d in found.people],
                [(d.box, d.confidence) for d in found.phones],
            )

        scored = []
        for clip in clips:
            outcome = proctoring.run_clip(
                clip,
                face_boxes=face_boxes,
                scene=scene,
                durations=Durations(),
                process_fps=args.process_fps,
                options=options,
            )
            scored.append(proctoring.score(outcome, clip.labels, tolerance=args.tolerance))
        result["events"] = proctoring.summarise(scored)
        result["settings"] = {
            "process_fps": args.process_fps,
            "tolerance_seconds": args.tolerance,
            "options": dataclasses.asdict(options),
            "min_person_size": args.min_person_size,
            "min_phone_size": args.min_phone_size,
        }

    if args.throughput:
        from harness import latency
        from mrsad_ml import FaceEmbedder
        from mrsad_ml import stack_faces as stack

        embedder = FaceEmbedder.stock_vggface2(torch_threads=args.threads)
        result["throughput"] = latency.measure(
            detector=detector,
            embed_faces=lambda _frame, found: embedder.embed(stack(found)),
            objects=objects,
            threads=args.threads,
        )

    print(json.dumps(result, indent=1))
    if args.out:
        existing = json.loads(args.out.read_text(encoding="utf-8")) if args.out.is_file() else {}
        existing[args.label] = result
        args.out.write_text(json.dumps(existing, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
