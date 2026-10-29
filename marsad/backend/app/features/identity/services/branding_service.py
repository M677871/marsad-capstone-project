"""University branding (name + logo URL), always sourced live from the SIS (spec §7, principle 8).

A short TTL cache avoids an SIS round-trip on every page load. If the SIS is briefly
unreachable, the last value fetched from the SIS is served rather than failing the header.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from app.core.sis_client import SISDirectory, SISUnavailableError, SISUniversity

# The logger keeps the name it had before this module moved (identity/branding.py).
logger = logging.getLogger("app.features.identity.branding")


@dataclass(frozen=True)
class _CacheEntry:
    value: SISUniversity
    fetched_at: float


class BrandingService:
    def __init__(
        self,
        sis_client: SISDirectory,
        *,
        ttl_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._sis = sis_client
        self._ttl = ttl_seconds
        self._clock = clock
        self._cache: dict[str, _CacheEntry] = {}

    async def get(self, sis_university_id: str) -> SISUniversity:
        cached = self._cache.get(sis_university_id)
        if cached is not None and self._clock() - cached.fetched_at < self._ttl:
            return cached.value
        try:
            value = await self._sis.get_university(sis_university_id)
        except SISUnavailableError:
            if cached is None:
                raise
            logger.warning("SIS unreachable; serving last known branding for %s", sis_university_id)
            return cached.value
        self._cache[sis_university_id] = _CacheEntry(value=value, fetched_at=self._clock())
        return value
