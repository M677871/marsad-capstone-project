"""Which of a frame's people count: those whose track has lasted `min_hits` frames (an option, off;
docs/ML_PIPELINE.md, P-TRACK).
"""

from __future__ import annotations

from collections.abc import Sequence

from mrsad_ml.proctoring.config.tracker_config import TrackerConfig
from mrsad_ml.proctoring.domain.box_geometry import Box
from mrsad_ml.proctoring.domain.tracked_person import TrackedPerson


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
