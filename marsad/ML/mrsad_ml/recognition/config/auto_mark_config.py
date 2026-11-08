"""The auto-mark level: the score below which the camera suggests instead of marking."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AutoMarkConfig:
    """The auto-mark level (rules/auto_mark_level.py; docs/ML_PIPELINE.md Part 3, R-LEVEL).

    `decide` accepts a face at MATCH_ACCEPT (0.47). That level was calibrated per comparison; a face
    in front of a class camera is compared with every photo of every roster student, so a stranger
    (a painting, a poster, the instructor, a visitor) clears it far more often than one comparison
    in a hundred. With `level` set, an accept whose score is below it becomes a review: the
    instructor sees it under "Needs your decision" and the camera never marks it. `None` turns the
    rule off. The backend's MATCH_AUTO_MARK_LEVEL carries the same default (a test pins them).
    0.70 since 2026-11-05, the team's decision: nobody is marked present below it.
    """

    level: float | None = 0.70
