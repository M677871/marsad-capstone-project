"""The ONLY module in Mrsad permitted to talk to the SIS (spec §4.2).

Every SIS interaction goes through `SISClient`: the public key used to verify login tokens,
the read-only roster/data API (spec §3.5), a userinfo lookup, and the single permitted write —
dropping a student (`DELETE /sections/:id/roster/:studentId`, spec §4.6).

Responses are validated against the documented contract; any mismatch raises
`SISContractError` rather than letting malformed data into Mrsad.
"""

import asyncio
import time
from collections.abc import Callable
from datetime import date
from datetime import time as time_of_day
from typing import Any, Literal
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

# --------------------------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------------------------


class SISError(Exception):
    """Base class for every failure talking to the SIS."""


class SISUnavailableError(SISError):
    """The SIS could not be reached, timed out, or failed with a 5xx."""


class SISResponseError(SISError):
    """The SIS answered with a 4xx error."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(f"SIS returned {status_code} {code}: {message}")
        self.status_code = status_code
        self.code = code
        self.message = message


class SISContractError(SISError):
    """The SIS response did not match the documented contract."""


# --------------------------------------------------------------------------------------------
# Contract models (spec §3.4/§3.5; exact shapes in SIS/CLAUDE.md)
# --------------------------------------------------------------------------------------------


class _SISModel(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class SISUniversity(_SISModel):
    id: str
    name: str
    logo_url: str | None


class SISSemester(_SISModel):
    id: str
    university_id: str
    name: str
    start_date: date
    end_date: date


class SISStudent(_SISModel):
    id: str
    user_id: str
    university_id: str
    name: str
    student_number: str
    status: Literal["active", "inactive"]
    email: str
    phone: str | None


class SISInstructor(_SISModel):
    id: str
    user_id: str
    university_id: str
    name: str
    email: str
    phone: str | None


class SISCourse(_SISModel):
    id: str
    university_id: str
    course_code: str
    course_name: str


class SISSection(_SISModel):
    id: str
    course_id: str
    semester_id: str
    section_name: str
    instructor_id: str | None
    room: str | None


class SISScheduleEntry(_SISModel):
    id: str
    section_id: str
    day_of_week: Literal[
        "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"
    ]
    start_time: time_of_day
    end_time: time_of_day


class SISAssignedSection(_SISModel):
    id: str
    course_id: str
    semester_id: str
    section_name: str


class SISUserInfoUser(_SISModel):
    id: str
    email: str
    role: Literal["director", "instructor", "student"]
    university_id: str


class SISUserInfoProfile(_SISModel):
    name: str


class SISUserInfo(_SISModel):
    user: SISUserInfoUser
    profile: SISUserInfoProfile | None


class _PublicKeyResponse(_SISModel):
    publicKey: str  # noqa: N815  (field name fixed by the SIS contract)


class _DropResponse(_SISModel):
    success: Literal[True]


# --------------------------------------------------------------------------------------------
# Client
# --------------------------------------------------------------------------------------------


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

    # ---- transport -------------------------------------------------------------------------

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

    # ---- authentication (spec §3.4) --------------------------------------------------------

    async def get_public_key(self, *, force_refresh: bool = False) -> str:
        """The SIS's RS256 public key, cached.

        `force_refresh` (used after a signature failure, to pick up a rotated key) is
        rate-limited. If the SIS is unreachable but a key was fetched before, the cached key is
        returned so existing sessions keep working during an SIS outage.
        """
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

    # ---- read-only roster/data API (spec §3.5) ---------------------------------------------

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

    # ---- the ONE permitted write (spec §3.5 / §4.6) ----------------------------------------

    async def drop_enrollment(
        self, section_id: str, student_id: str, *, acting_user_token: str
    ) -> None:
        """Marks the enrollment dropped in the SIS — the university's system of record.

        Sends Mrsad's service key AND the acting instructor's/director's own SIS token so the
        SIS independently authorizes the drop. Raises on any failure; callers must not change
        local state unless this returns normally.
        """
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
