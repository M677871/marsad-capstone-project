import time
from collections import deque
from collections.abc import Callable


class FailureRateLimiter:
    """Counts failures per key inside a sliding window."""

    def __init__(
        self,
        max_failures: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_failures = max_failures
        self._window = window_seconds
        self._clock = clock
        self._failures: dict[str, deque[float]] = {}

    def _recent(self, key: str) -> deque[float] | None:
        entries = self._failures.get(key)
        if entries is None:
            return None
        cutoff = self._clock() - self._window
        while entries and entries[0] <= cutoff:
            entries.popleft()
        if not entries:
            del self._failures[key]
            return None
        return entries

    def is_blocked(self, key: str) -> bool:
        entries = self._recent(key)
        return entries is not None and len(entries) >= self._max_failures

    def record_failure(self, key: str) -> None:
        entries = self._recent(key)
        if entries is None:
            entries = self._failures[key] = deque()
        entries.append(self._clock())

    def admit(self, key: str) -> bool:
        """Count an attempt BEFORE knowing whether it succeeds; False if already over the limit."""
        if self.is_blocked(key):
            return False
        self.record_failure(key)
        return True

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)

    def release(self, key: str) -> None:
        """Give back the most recent attempt `admit` counted for `key` (it succeeded)."""
        entries = self._failures.get(key)
        if entries:
            entries.pop()
            if not entries:
                del self._failures[key]

    @property
    def tracked_keys(self) -> int:
        """How many keys currently hold a failure (for tests and diagnostics)."""
        return len(self._failures)
