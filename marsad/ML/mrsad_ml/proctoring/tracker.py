"""Following person boxes across frames, so "two people in a seat" means two bodies rather than
one body detected twice. A small IoU tracker: students sit still.

`confirmed_people` is an option (`TrackerConfig.min_hits`, off): only people whose track has
lasted a few frames count in the seat checks.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from mrsad_ml.config import TrackerConfig
from mrsad_ml.proctoring.geometry import Box, iou


@dataclass
class TrackedPerson:
    """One person box followed across frames, so "two people in a seat" means two bodies rather
    than one body detected twice."""

    track_id: int
    box: Box
    last_seen: datetime
    misses: int = 0
    #: Frames this track has been matched in, its first included.
    hits: int = 1


class PersonTracker:
    """A small IoU tracker. Students sit still, so this does not need to be clever."""

    def __init__(
        self,
        *,
        iou_threshold: float = TrackerConfig.iou_threshold,
        max_misses: int = TrackerConfig.max_misses,
    ) -> None:
        self.iou_threshold = iou_threshold
        self.max_misses = max_misses
        self._tracks: dict[int, TrackedPerson] = {}
        self._next_id = 1

    @property
    def tracks(self) -> list[TrackedPerson]:
        return list(self._tracks.values())

    def update(self, boxes: list[Box], *, now: datetime) -> list[TrackedPerson]:
        """Match this frame's boxes to existing tracks; return the tracks seen in it."""
        unmatched = set(self._tracks)
        seen: list[TrackedPerson] = []

        for box in boxes:
            best_id, best_iou = None, self.iou_threshold
            for track_id in unmatched:
                score = iou(box, self._tracks[track_id].box)
                if score >= best_iou:
                    best_id, best_iou = track_id, score
            if best_id is None:
                track = TrackedPerson(track_id=self._next_id, box=box, last_seen=now)
                self._tracks[self._next_id] = track
                self._next_id += 1
            else:
                track = self._tracks[best_id]
                track.box = box
                track.last_seen = now
                track.misses = 0
                track.hits += 1
                unmatched.discard(best_id)
            seen.append(track)

        for track_id in unmatched:
            self._tracks[track_id].misses += 1
            if self._tracks[track_id].misses > self.max_misses:
                del self._tracks[track_id]
        return seen


def confirmed_people(
    people: Sequence[tuple[Box, float]],
    tracks: Sequence[TrackedPerson],
    *,
    min_hits: int = TrackerConfig.min_hits,
) -> list[tuple[Box, float]]:
    """The people of this frame whose track has been seen in at least `min_hits` frames.

    `tracks` is what `PersonTracker.update` returned for this frame's boxes, in the same order.
    With `min_hits=1` (the default) every person is kept.
    """
    return [person for person, track in zip(people, tracks, strict=True) if track.hits >= min_hits]
