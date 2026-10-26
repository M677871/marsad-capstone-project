"""A controllable HTTP double of the mock SIS contract, for unit/API tests only.

It serves the documented SIS/CLAUDE.md contract through respx so tests can control keys, data,
and failures precisely (key rotation, outages, contract violations). Real integration against
the running mock SIS is covered separately by tests/live (marker `sis_live`).
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
import respx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

FAKE_SIS_URL = "http://sis.test"
SERVICE_KEY = "test-service-key-0123456789abcdef0123456789abcdef"
ISSUER = "mrsad-mock-sis"


def generate_keypair() -> tuple[str, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    public_pem = (
        key.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    return private_pem, public_pem


def default_data() -> dict[str, Any]:
    """University U1: instructors I1 (sections S1, S2 of C1) and I2 (S3 of C2), students ST1-ST4."""
    return {
        "university": {
            "id": "U1",
            "name": "Fake University",
            "logo_url": "https://cdn.test/u1.svg",
        },
        "semesters": [
            {
                "id": "SEM1",
                "university_id": "U1",
                "name": "Fall 2026",
                "start_date": "2026-09-14",
                "end_date": "2026-12-31",
            }
        ],
        "users": {
            "USR-DIR": {"role": "director", "email": "dir@u1.example", "name": "Dana Director"},
        },
        "students": [
            {
                "id": f"ST{n}",
                "user_id": f"USR-ST{n}",
                "university_id": "U1",
                "name": f"Student {n}",
                "student_number": f"S00{n}",
                "status": "active",
                "email": f"st{n}@u1.example",
                "phone": None,
            }
            for n in range(1, 5)
        ],
        "instructors": [
            {
                "id": "I1",
                "user_id": "USR-I1",
                "university_id": "U1",
                "name": "Ian One",
                "email": "i1@u1.example",
                "phone": "+96170000001",
            },
            {
                "id": "I2",
                "user_id": "USR-I2",
                "university_id": "U1",
                "name": "Ina Two",
                "email": "i2@u1.example",
                "phone": None,
            },
        ],
        "courses": [
            {"id": "C1", "university_id": "U1", "course_code": "CSIS222", "course_name": "DS"},
            {"id": "C2", "university_id": "U1", "course_code": "CS401", "course_name": "ML"},
        ],
        "sections": {
            "C1": [
                _section("S1", "C1", "A", "I1", "B201"),
                _section("S2", "C1", "B", "I1", "B202"),
            ],
            "C2": [_section("S3", "C2", "A", "I2", "C105")],
        },
        "schedules": {
            "S1": [_slot("SCH1", "S1", "Monday", "08:00", "09:30")],
            "S2": [_slot("SCH2", "S2", "Monday", "08:00", "09:30")],
            "S3": [
                _slot("SCH3", "S3", "Tuesday", "11:00", "12:30"),
                _slot("SCH4", "S3", "Thursday", "11:00", "12:30"),
            ],
        },
        "rosters": {"S1": ["ST1", "ST2"], "S2": ["ST3", "ST4"], "S3": ["ST1", "ST3"]},
        "assignments": {"I1": ["S1", "S2"], "I2": ["S3"]},
    }


def _section(sid: str, course: str, name: str, instructor: str | None, room: str) -> dict[str, Any]:
    return {
        "id": sid,
        "course_id": course,
        "semester_id": "SEM1",
        "section_name": name,
        "instructor_id": instructor,
        "room": room,
    }


def _slot(sid: str, section: str, day: str, start: str, end: str) -> dict[str, Any]:
    return {
        "id": sid,
        "section_id": section,
        "day_of_week": day,
        "start_time": start,
        "end_time": end,
    }


def _error(status: int, code: str, message: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "message": message}})


@dataclass
class FakeSIS:
    data: dict[str, Any] = field(default_factory=default_data)
    router: respx.Router = field(
        default_factory=lambda: respx.Router(base_url=FAKE_SIS_URL, assert_all_called=False)
    )
    down: bool = False
    public_key_calls: int = 0
    university_calls: int = 0
    #: (section_id, student_id) for every drop the SIS actually accepted, in order.
    dropped: list[tuple[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.private_key, self.public_key = generate_keypair()
        self._routes()

    # -- helpers ---------------------------------------------------------------------------

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.router.handler)

    def rotate_keys(self) -> None:
        self.private_key, self.public_key = generate_keypair()

    def token(
        self,
        user_id: str,
        role: str,
        university_id: str = "U1",
        *,
        expires_in: int = 3600,
        private_key: str | None = None,
        **overrides: Any,
    ) -> str:
        now = datetime.now(UTC)
        payload = {
            "sub": user_id,
            "user_id": user_id,
            "role": role,
            "university_id": university_id,
            "iss": ISSUER,
            "aud": ["mock-sis", "mrsad"],
            "iat": now,
            "exp": now + timedelta(seconds=expires_in),
            **overrides,
        }
        return jwt.encode(payload, private_key or self.private_key, algorithm="RS256")

    def student_token(self, n: int = 1) -> str:
        return self.token(f"USR-ST{n}", "student")

    def instructor_token(self, instructor: str = "I1") -> str:
        return self.token(f"USR-{instructor}", "instructor")

    def director_token(self) -> str:
        return self.token("USR-DIR", "director")

    # -- routes (the documented contract) --------------------------------------------------

    def _guard(self, request: httpx.Request, *, service: bool = True) -> httpx.Response | None:
        if self.down:
            raise httpx.ConnectError("SIS down", request=request)
        if service and request.headers.get("x-service-key") != SERVICE_KEY:
            return _error(401, "unauthorized", "Invalid service key")
        return None

    def _routes(self) -> None:
        r = self.router

        def public_key(request: httpx.Request) -> httpx.Response:
            if self.down:
                raise httpx.ConnectError("SIS down", request=request)
            self.public_key_calls += 1
            return httpx.Response(200, json={"publicKey": self.public_key})

        def university(request: httpx.Request, uid: str) -> httpx.Response:
            if (denied := self._guard(request)) is not None:
                return denied
            self.university_calls += 1
            if uid != self.data["university"]["id"]:
                return _error(404, "not_found", "University not found")
            return httpx.Response(200, json=self.data["university"])

        def collection(key: str) -> Any:
            def handler(request: httpx.Request, uid: str) -> httpx.Response:
                if (denied := self._guard(request)) is not None:
                    return denied
                return httpx.Response(200, json=self.data[key])

            return handler

        def semesters(request: httpx.Request) -> httpx.Response:
            if (denied := self._guard(request)) is not None:
                return denied
            return httpx.Response(200, json=self.data["semesters"])

        def keyed(key: str, *, transform: Any = None) -> Any:
            def handler(request: httpx.Request, item: str) -> httpx.Response:
                if (denied := self._guard(request)) is not None:
                    return denied
                value = self.data[key].get(item, [])
                return httpx.Response(200, json=transform(value) if transform else value)

            return handler

        def userinfo(request: httpx.Request) -> httpx.Response:
            if self.down:
                raise httpx.ConnectError("SIS down", request=request)
            token = request.headers.get("authorization", "").removeprefix("Bearer ")
            claims = jwt.decode(token, self.public_key, algorithms=["RS256"], audience="mock-sis")
            user = self.data["users"].get(claims["user_id"])
            if user is None:
                return _error(401, "unauthorized", "User no longer exists")
            return httpx.Response(
                200,
                json={
                    "user": {
                        "id": claims["user_id"],
                        "email": user["email"],
                        "role": user["role"],
                        "university_id": claims["university_id"],
                        "phone": None,
                    },
                    "profile": {"id": "P", "name": user["name"]},
                    "university": self.data["university"],
                },
            )

        def assigned(request: httpx.Request, item: str) -> httpx.Response:
            if (denied := self._guard(request)) is not None:
                return denied
            all_sections = {s["id"]: s for group in self.data["sections"].values() for s in group}
            rows = [all_sections[sid] for sid in self.data["assignments"].get(item, [])]
            return httpx.Response(200, json=rows)

        seg = "(?P<{}>[^/]+)"

        def health(request: httpx.Request) -> httpx.Response:
            if self.down:
                raise httpx.ConnectError("SIS down", request=request)
            return httpx.Response(200, json={"status": "ok"})

        r.get("/health").mock(side_effect=health)
        r.get("/auth/public-key").mock(side_effect=public_key)
        r.get("/auth/me").mock(side_effect=userinfo)
        r.get("/semesters").mock(side_effect=semesters)
        r.get(path__regex=f"^/universities/{seg.format('uid')}$").mock(side_effect=university)
        for name in ("students", "instructors", "courses"):
            r.get(path__regex=f"^/universities/{seg.format('uid')}/{name}$").mock(
                side_effect=collection(name)
            )
        r.get(path__regex=f"^/courses/{seg.format('item')}/sections$").mock(
            side_effect=keyed("sections")
        )
        r.get(path__regex=f"^/sections/{seg.format('item')}/schedule$").mock(
            side_effect=keyed("schedules")
        )
        r.get(path__regex=f"^/sections/{seg.format('item')}/roster$").mock(
            side_effect=keyed("rosters")
        )
        r.get(path__regex=f"^/instructors/{seg.format('item')}/assigned-sections$").mock(
            side_effect=assigned
        )

        def drop(request: httpx.Request, item: str, student: str) -> httpx.Response:
            """The ONE write Mrsad may make (spec §3.5).

            Modelled as the real SIS behaves: the service key alone is not enough — a user
            token is required as well, and the SIS decides for itself whether that person may
            drop this student. Idempotent, so a retry after a failure is safe.
            """
            if (denied := self._guard(request)) is not None:
                return denied
            authorization = request.headers.get("Authorization", "")
            if not authorization.startswith("Bearer "):
                return httpx.Response(
                    401,
                    json={
                        "error": {
                            "code": "user_token_required",
                            "message": "A user token is required",
                        }
                    },
                )
            try:
                jwt.decode(
                    authorization.removeprefix("Bearer "),
                    self.public_key,
                    algorithms=["RS256"],
                    issuer=ISSUER,
                    audience="mock-sis",
                )
            except jwt.PyJWTError:
                return httpx.Response(
                    401, json={"error": {"code": "invalid_token", "message": "Invalid token"}}
                )

            roster = self.data["rosters"].get(item)
            if roster is None:
                return httpx.Response(
                    404, json={"error": {"code": "not_found", "message": "No such section"}}
                )
            if student in roster:
                roster.remove(student)
                self.dropped.append((item, student))
            return httpx.Response(200, json={"success": True})

        r.delete(
            path__regex=f"^/sections/{seg.format('item')}/roster/{seg.format('student')}$"
        ).mock(side_effect=drop)
