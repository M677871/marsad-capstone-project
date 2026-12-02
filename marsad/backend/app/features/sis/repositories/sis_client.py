"""The only code that reads from or writes to the SIS (one write: the drop)."""

import asyncio
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import httpx
from pydantic import TypeAdapter, ValidationError

from app.features.sis.dto.sis_contract_dto import (
    SISAssignedSection,
    SISCourse,
    SISInstructor,
    SISScheduleEntry,
    SISSection,
    SISSemester,
    SISStudent,
    SISUniversity,
    SISUserInfo,
    _DropResponse,
    _PublicKeyResponse,
)
from app.features.sis.exceptions.sis_errors import (
    SISContractError,
    SISError,
    SISResponseError,
    SISUnavailableError,
)


def _segment(value: str) -> str:
    return quote(value, safe="")


class SISClient:
    def __init__(
        self,
        *,
        base_url: str,
        service_key: str,
        timeout_seconds: float,
        public_key_ttl_seconds: float,
        public_key_refetch_min_seconds: float,
        max_concurrent_requests: int,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout_seconds,
            transport=transport,
            headers={"Accept": "application/json"},
        )
        self._service_headers = {"X-Service-Key": service_key}
        self._key_ttl = public_key_ttl_seconds
        self._key_refetch_min = public_key_refetch_min_seconds
        self._clock = clock
        self._public_key: str | None = None
        self._public_key_fetched_at = 0.0
        self._key_lock = asyncio.Lock()
        self._semaphore = asyncio.Semaphore(max_concurrent_requests)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _request(
        self, method: str, path: str, *, headers: dict[str, str] | None = None
    ) -> Any:
        async with self._semaphore:
            try:
                response = await self._http.request(method, path, headers=headers)
            except httpx.TimeoutException as exc:
                raise SISUnavailableError(f"SIS request timed out: {method} {path}") from exc
            except httpx.TransportError as exc:
                raise SISUnavailableError(f"SIS is unreachable: {method} {path} ({exc})") from exc

        if response.status_code >= 500:
            raise SISUnavailableError(f"SIS failed with {response.status_code}: {method} {path}")
        if response.status_code >= 400:
            code, message = "sis_error", response.reason_phrase
            try:
                error = response.json()["error"]
                code, message = str(error["code"]), str(error["message"])
            except (ValueError, KeyError, TypeError):
                pass
            raise SISResponseError(response.status_code, code, message)
        try:
            return response.json()
        except ValueError as exc:
            raise SISContractError(f"SIS returned non-JSON for {method} {path}") from exc

    @staticmethod
    def _parse[T](adapter: TypeAdapter[T], data: Any, what: str) -> T:
        try:
            return adapter.validate_python(data)
        except ValidationError as exc:
            raise SISContractError(f"Unexpected SIS response for {what}: {exc}") from exc

    async def _get_service[T](self, path: str, adapter: TypeAdapter[T]) -> T:
        data = await self._request("GET", path, headers=self._service_headers)
        return self._parse(adapter, data, f"GET {path}")

    async def get_public_key(self, *, force_refresh: bool = False) -> str:
        """The SIS's RS256 public key, cached."""
        async with self._key_lock:
            age = self._clock() - self._public_key_fetched_at
            if self._public_key is not None:
                if not force_refresh and age < self._key_ttl:
                    return self._public_key
                if force_refresh and age < self._key_refetch_min:
                    return self._public_key
            try:
                data = await self._request("GET", "/auth/public-key")
            except SISUnavailableError:
                if self._public_key is not None:
                    return self._public_key
                raise
            parsed = self._parse(_PUBLIC_KEY_ADAPTER, data, "GET /auth/public-key")
            if "BEGIN PUBLIC KEY" not in parsed.publicKey:
                raise SISContractError("SIS public key is not a PEM-encoded public key")
            self._public_key = parsed.publicKey
            self._public_key_fetched_at = self._clock()
            return self._public_key

    async def get_userinfo(self, user_token: str) -> SISUserInfo:
        """Profile of the token's owner (used for directors, who have no synced local record)."""
        data = await self._request(
            "GET", "/auth/me", headers={"Authorization": f"Bearer {user_token}"}
        )
        return self._parse(_USERINFO_ADAPTER, data, "GET /auth/me")

    async def get_university(self, university_id: str) -> SISUniversity:
        return await self._get_service(f"/universities/{_segment(university_id)}", _UNIVERSITY)

    async def list_semesters(self, university_id: str) -> list[SISSemester]:
        return await self._get_service(
            f"/semesters?university_id={_segment(university_id)}", _SEMESTERS
        )

    async def list_students(self, university_id: str) -> list[SISStudent]:
        return await self._get_service(
            f"/universities/{_segment(university_id)}/students", _STUDENTS
        )

    async def list_instructors(self, university_id: str) -> list[SISInstructor]:
        return await self._get_service(
            f"/universities/{_segment(university_id)}/instructors", _INSTRUCTORS
        )

    async def list_courses(self, university_id: str) -> list[SISCourse]:
        return await self._get_service(f"/universities/{_segment(university_id)}/courses", _COURSES)

    async def list_sections(self, course_id: str) -> list[SISSection]:
        return await self._get_service(f"/courses/{_segment(course_id)}/sections", _SECTIONS)

    async def get_schedule(self, section_id: str) -> list[SISScheduleEntry]:
        return await self._get_service(f"/sections/{_segment(section_id)}/schedule", _SCHEDULE)

    async def get_roster(self, section_id: str) -> list[str]:
        """Currently enrolled student ids for a section."""
        return await self._get_service(f"/sections/{_segment(section_id)}/roster", _ROSTER)

    async def list_assigned_sections(self, instructor_id: str) -> list[SISAssignedSection]:
        return await self._get_service(
            f"/instructors/{_segment(instructor_id)}/assigned-sections", _ASSIGNED
        )

    async def check_health(self) -> bool:
        try:
            await self._request("GET", "/health")
        except SISError:
            return False
        return True

    async def drop_enrollment(
        self, section_id: str, student_id: str, *, acting_user_token: str
    ) -> None:
        """Marks the enrollment dropped in the SIS — the university's system of record."""
        data = await self._request(
            "DELETE",
            f"/sections/{_segment(section_id)}/roster/{_segment(student_id)}",
            headers={**self._service_headers, "Authorization": f"Bearer {acting_user_token}"},
        )
        self._parse(_DROP_ADAPTER, data, "DELETE /sections/:id/roster/:studentId")


_PUBLIC_KEY_ADAPTER = TypeAdapter(_PublicKeyResponse)


_USERINFO_ADAPTER = TypeAdapter(SISUserInfo)


_DROP_ADAPTER = TypeAdapter(_DropResponse)


_UNIVERSITY = TypeAdapter(SISUniversity)


_SEMESTERS = TypeAdapter(list[SISSemester])


_STUDENTS = TypeAdapter(list[SISStudent])


_INSTRUCTORS = TypeAdapter(list[SISInstructor])


_COURSES = TypeAdapter(list[SISCourse])


_SECTIONS = TypeAdapter(list[SISSection])


_SCHEDULE = TypeAdapter(list[SISScheduleEntry])


_ROSTER = TypeAdapter(list[str])


_ASSIGNED = TypeAdapter(list[SISAssignedSection])
