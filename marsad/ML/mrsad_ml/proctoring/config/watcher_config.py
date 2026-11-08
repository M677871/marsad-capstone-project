"""The watcher's gap tolerance, and the `clear_after` option (off)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WatcherConfig:
    #: A gap longer than this means the condition stopped rather than a frame being dropped.
    #: At 2-7 fps a two-second gap is ordinary; five seconds is not.
    gap_tolerance: float = 5.0
    #: An option, off (None): end a condition once its seat has been checked and found clear for
    #: this many seconds, even inside `gap_tolerance`. Without it, a student who looks up for
    #: less than `gap_tolerance` keeps the "face not visible" clock running. P-CLEAR in
    #: docs/ML_PIPELINE.md; needs labelled footage before it is turned on.
    clear_after: float | None = None
