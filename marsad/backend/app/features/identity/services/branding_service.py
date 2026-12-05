import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from app.features.sis import SISDirectory, SISError, SISUnavailableError, SISUniversity
from app.shared.errors import APIError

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


async def branding_for(branding: BrandingService, sis_university_id: str) -> SISUniversity:
    """The university's branding, with SIS failures as API errors (503 unreachable, else 502)."""
    try:
        return await branding.get(sis_university_id)
    except SISUnavailableError as exc:
        raise APIError(503, "sis_unavailable", "The SIS is unreachable") from exc
    except SISError as exc:
        raise APIError(502, "sis_error", "Could not load university branding from the SIS") from exc
