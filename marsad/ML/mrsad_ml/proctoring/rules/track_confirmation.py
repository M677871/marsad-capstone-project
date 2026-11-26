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
    """The people of this frame whose track has been seen in at least `min_hits` frames."""
    return [person for person, track in zip(people, tracks, strict=True) if track.hits >= min_hits]
