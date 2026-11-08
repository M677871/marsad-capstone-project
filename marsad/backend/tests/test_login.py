"""The one-page login, POST /api/auth/login (added 2026-11-07).

A Platform Admin is verified locally and never reaches the SIS; anyone else is signed in at the
SIS server to server, and the SIS's token comes back unchanged and passes the unchanged
`verify_sis_token`. Every refusal is one generic 401; both limiters answer 429; the password
never appears in a response, an error body, a log line or an exception.

The SIS is the respx contract double (tests/fake_sis.py) with a `POST /auth/login` added here.
Every password is generated when this module loads: none is written down anywhere.
"""

import json
import logging
import secrets
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx
import jwt
import pytest
from pydantic import SecretStr

from app.cli import create_platform_admin
from app.core.auth import verify_admin_token, verify_sis_token
from app.core.sis_client import (
    SISLoginClient,
    SISResponseError,
    SISUnavailableError,
)
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_sis import FAKE_SIS_URL, FakeSIS

SIS_PASSWORD = secrets.token_urlsafe(18)
ADMIN_PASSWORD = secrets.token_urlsafe(18)
ADMIN = "platform.admin@mrsad.example"
#: email -> (SIS user id, role, active)
SIS_USERS = {
    "dir@u1.example": ("USR-DIR", "director", True),
    "i1@u1.example": ("USR-I1", "instructor", True),
    "st1@u1.example": ("USR-ST1", "student", True),
    "st4@u1.example": ("USR-ST4", "student", False),
}
LOGIN = "/api/auth/login"
GENERIC = {
    "error": {"code": "invalid_credentials", "message": "Incorrect username, email or password."}
}


class SISLogins:
    """`POST /auth/login` on the fake SIS, as spec §3.4 documents it; counts its calls."""

    def __init__(self, sis: FakeSIS) -> None:
        self.sis = sis
        self.calls: list[str] = []
        self.mode = "normal"
        sis.router.post("/auth/login").mock(side_effect=self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.calls.append(body["email"])
        if self.mode == "timeout":
            raise httpx.ReadTimeout("timed out", request=request)
        if self.mode == "down":
            raise httpx.ConnectError("refused", request=request)
        if self.mode == "500":
            return httpx.Response(500, json={"error": {"code": "internal", "message": "boom"}})
        if self.mode == "garbage":
            return httpx.Response(200, json={"unexpected": True})
        user = SIS_USERS.get(body["email"])
        if user is None or body["password"] != SIS_PASSWORD:
            return httpx.Response(
                401,
                json={
                    "error": {"code": "invalid_credentials", "message": "Invalid email or password"}
                },
            )
        user_id, role, active = user
        if not active:
            return httpx.Response(
                403,
                json={
                    "error": {
                        "code": "account_inactive",
                        "message": "This student account is inactive",
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "token": self.sis.token(user_id, role),
                "user": {"id": user_id, "role": role, "university_id": "U1"},
            },
        )


@pytest.fixture
async def site(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    settings = make_settings(login_failure_min_seconds=0.0)
    async for context in build_api(settings, fake_sis):
        await create_platform_admin(
            context.app.state.db.sessionmaker, email=ADMIN, password=ADMIN_PASSWORD, bcrypt_rounds=4
        )
        yield context


@pytest.fixture
def logins(site: Api) -> SISLogins:
    return SISLogins(site.sis)


async def log_in(api: Api, identifier: str, password: str) -> httpx.Response:
    return await api.client.post(LOGIN, json={"identifier": identifier, "password": password})


# -- university users, signed in at the SIS -----------------------------------------------------


@pytest.mark.parametrize(
    ("email", "role"),
    [
        ("dir@u1.example", "director"),
        ("i1@u1.example", "instructor"),
        ("st1@u1.example", "student"),
    ],
)
async def test_a_university_user_gets_the_sis_token_unchanged(
    site: Api, logins: SISLogins, email: str, role: str
) -> None:
    response = await log_in(site, email, SIS_PASSWORD)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["kind"] == "sis"
    assert body["token_type"] == "bearer"
    assert 3500 <= body["expires_in"] <= 3600
    assert logins.calls == [email]
    # The existing validation accepts it, with the claims the SIS put in.
    claims = await verify_sis_token(
        body["access_token"], site.app.state.sis_client, issuer="mrsad-mock-sis", audience="mrsad"
    )
    assert claims.role.value == role
    decoded = jwt.decode(body["access_token"], options={"verify_signature": False})
    assert decoded["aud"] == ["mock-sis", "mrsad"]
    assert decoded["iss"] == "mrsad-mock-sis"
    assert decoded["sub"] == decoded["user_id"]


async def test_after_login_the_app_behaves_as_before(site: Api, logins: SISLogins) -> None:
    await site.onboard()
    token = (await log_in(site, "i1@u1.example", SIS_PASSWORD)).json()["access_token"]
    me = await site.client.get("/api/me", headers=bearer(token))
    assert me.status_code == 200, me.text
    assert me.json()["role"] == "instructor"
    # A SIS token still never grants admin access.
    assert (
        await site.client.get("/api/admin/universities", headers=bearer(token))
    ).status_code == 401


async def test_the_identifier_is_trimmed_and_case_folded_like_the_sis(
    site: Api, logins: SISLogins
) -> None:
    response = await log_in(site, "  DIR@U1.Example ", SIS_PASSWORD)
    assert response.status_code == 200
    assert logins.calls == ["dir@u1.example"]


# -- the Platform Admin, verified locally ---------------------------------------------------------


async def test_the_platform_admin_signs_in_locally_and_the_sis_is_never_called(
    site: Api, logins: SISLogins
) -> None:
    response = await log_in(site, ADMIN, ADMIN_PASSWORD)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["kind"] == "admin"
    assert body["expires_in"] == site.settings.admin_jwt_ttl_seconds
    verify_admin_token(
        body["access_token"], secret=site.settings.admin_jwt_secret.get_secret_value()
    )
    assert logins.calls == []
    # An admin token still never grants university access.
    assert (
        await site.client.get("/api/me", headers=bearer(body["access_token"]))
    ).status_code == 401


async def test_a_wrong_admin_password_is_never_forwarded_to_the_sis(
    site: Api, logins: SISLogins
) -> None:
    response = await log_in(site, ADMIN.upper(), SIS_PASSWORD)
    assert response.status_code == 401
    assert response.json() == GENERIC
    assert logins.calls == []


# -- one generic refusal --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("identifier", "password"),
    [
        ("dir@u1.example", "wrong-" + SIS_PASSWORD),  # wrong password
        ("nobody@u1.example", SIS_PASSWORD),  # unknown user
        ("st4@u1.example", SIS_PASSWORD),  # inactive at the SIS (403 there)
        ("", SIS_PASSWORD),  # empty identifier
        ("dir@u1.example", ""),  # empty password
        ("x" * 250 + "@u1.example", SIS_PASSWORD),  # longer than any address
        ("dir@u1.example", "p" * 129),  # longer than the SIS allows
        ("dana", SIS_PASSWORD),  # a "username": no account is one
        ("dir@u1.example\x00", SIS_PASSWORD),  # odd characters
    ],
    # Named cases: a parameter value (a password) must never become part of a test id.
    ids=[
        "wrong-password",
        "unknown-user",
        "inactive-at-the-sis",
        "empty-identifier",
        "empty-password",
        "identifier-too-long",
        "password-too-long",
        "a-username",
        "control-character",
    ],
)
async def test_every_refusal_is_the_same_401(
    site: Api, logins: SISLogins, identifier: str, password: str
) -> None:
    response = await log_in(site, identifier, password)
    assert response.status_code == 401
    assert response.json() == GENERIC
    assert response.headers["content-type"] == "application/json"


async def test_input_no_account_can_have_never_reaches_the_sis(
    site: Api, logins: SISLogins
) -> None:
    for identifier, password in [("", "x"), ("dana", SIS_PASSWORD), ("dir@u1.example", "p" * 129)]:
        await log_in(site, identifier, password)
    assert logins.calls == []


async def test_a_failure_takes_at_least_the_minimum_time(fake_sis: FakeSIS) -> None:
    settings = make_settings(login_failure_min_seconds=0.4)
    async for site in build_api(settings, fake_sis):
        SISLogins(site.sis)
        for identifier in ("nobody@u1.example", "dana"):
            started = time.monotonic()
            response = await log_in(site, identifier, "whatever")
            assert response.status_code == 401
            assert time.monotonic() - started >= 0.4


# -- the SIS unavailable ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "status"), [("down", 503), ("timeout", 503), ("500", 503), ("garbage", 502)]
)
async def test_an_unavailable_sis_is_the_existing_sis_error_without_details(
    site: Api, logins: SISLogins, mode: str, status: int
) -> None:
    logins.mode = mode
    response = await log_in(site, "dir@u1.example", SIS_PASSWORD)
    assert response.status_code == status
    assert response.json()["error"]["code"] in {"sis_unavailable", "sis_error"}
    assert "details" not in response.json()["error"]


async def test_the_sis_being_down_does_not_count_towards_the_limits(
    site: Api, logins: SISLogins
) -> None:
    logins.mode = "down"
    for _ in range(site.settings.login_max_failures_per_identifier + 2):
        assert (await log_in(site, "dir@u1.example", SIS_PASSWORD)).status_code == 503
    logins.mode = "normal"
    assert (await log_in(site, "dir@u1.example", SIS_PASSWORD)).status_code == 200


# -- brute force ----------------------------------------------------------------------------------


async def test_too_many_attempts_on_one_identifier_lock_it(site: Api, logins: SISLogins) -> None:
    limit = site.settings.login_max_failures_per_identifier
    for _ in range(limit):
        assert (await log_in(site, "dir@u1.example", "wrong")).status_code == 401
    locked = await log_in(site, "dir@u1.example", SIS_PASSWORD)  # even the right password
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "too_many_attempts"
    assert locked.headers["retry-after"] == str(site.settings.login_window_seconds)
    assert len(logins.calls) == limit, "a locked identifier never reaches the SIS"
    # Another account, and the other endpoints, are not affected.
    assert (await log_in(site, "i1@u1.example", SIS_PASSWORD)).status_code == 200
    admin = await site.client.post(
        "/api/admin/auth/login", json={"email": ADMIN, "password": ADMIN_PASSWORD}
    )
    assert admin.status_code == 200


async def test_too_many_attempts_from_one_address_lock_it(fake_sis: FakeSIS) -> None:
    settings = make_settings(login_failure_min_seconds=0.0, login_max_failures_per_client=4)
    async for site in build_api(settings, fake_sis):
        SISLogins(site.sis)
        for n in range(4):
            assert (await log_in(site, f"user{n}@u1.example", "wrong")).status_code == 401
        assert (await log_in(site, "dir@u1.example", SIS_PASSWORD)).status_code == 429


async def test_a_success_gives_its_attempt_back(fake_sis: FakeSIS) -> None:
    """A classroom behind one address must not lock itself out by signing in."""
    settings = make_settings(login_failure_min_seconds=0.0, login_max_failures_per_client=3)
    async for site in build_api(settings, fake_sis):
        SISLogins(site.sis)
        for _ in range(6):
            assert (await log_in(site, "st1@u1.example", SIS_PASSWORD)).status_code == 200


async def test_a_success_clears_the_identifier_count(site: Api, logins: SISLogins) -> None:
    for _ in range(site.settings.login_max_failures_per_identifier - 1):
        await log_in(site, "dir@u1.example", "wrong")
    assert (await log_in(site, "dir@u1.example", SIS_PASSWORD)).status_code == 200
    for _ in range(site.settings.login_max_failures_per_identifier - 1):
        assert (await log_in(site, "dir@u1.example", "wrong")).status_code == 401


# -- the password never shows ------------------------------------------------------------------


async def test_the_password_is_in_no_response_body_and_no_log(
    site: Api, logins: SISLogins, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    bodies: list[str] = []
    cases: list[dict[str, Any]] = [
        {"identifier": "dir@u1.example", "password": SIS_PASSWORD},  # success
        {"identifier": "dir@u1.example", "password": SIS_PASSWORD + "x"},  # wrong
        {"identifier": ADMIN, "password": SIS_PASSWORD},  # admin, wrong
        {"identifier": "dir@u1.example", "password": SIS_PASSWORD * 60},  # over the field cap: 422
        {"identifier": ["not", "a", "string"], "password": SIS_PASSWORD},  # wrong type: 422
        {"password": SIS_PASSWORD},  # missing identifier: 422
        {"identifier": "dir@u1.example", "password": 12345678901234567890},  # number: 422
    ]
    for case in cases:
        response = await site.client.post(LOGIN, json=case)
        bodies.append(response.text)
    logins.mode = "down"
    bodies.append((await log_in(site, "dir@u1.example", SIS_PASSWORD)).text)
    logins.mode = "normal"
    for _ in range(site.settings.login_max_failures_per_identifier + 1):
        bodies.append((await log_in(site, "i1@u1.example", SIS_PASSWORD + "y")).text)
    assert any('"validation_error"' in body for body in bodies)
    assert any('"too_many_attempts"' in body for body in bodies)
    for secret in (SIS_PASSWORD, ADMIN_PASSWORD, "12345678901234567890"):
        assert all(secret not in body for body in bodies)
        assert secret not in caplog.text


async def test_sis_client_errors_carry_no_request_and_no_password() -> None:
    password = secrets.token_urlsafe(18)

    def refuse(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401, json={"error": {"code": "invalid_credentials", "message": password}}
        )

    def drop(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    for handler, expected in ((refuse, SISResponseError), (drop, SISUnavailableError)):
        client = SISLoginClient(
            base_url=FAKE_SIS_URL, timeout_seconds=5, transport=httpx.MockTransport(handler)
        )
        with pytest.raises(expected) as caught:
            await client.login("dir@u1.example", SecretStr(password))
        await client.aclose()
        assert password not in str(caught.value)
        assert password not in repr(caught.value)
        assert caught.value.__cause__ is None
        assert caught.value.__context__ is None or password not in repr(caught.value.__context__)


def test_the_request_model_never_shows_the_password() -> None:
    from app.features.identity.dto import LoginRequest

    model = LoginRequest(identifier="dir@u1.example", password=SecretStr(SIS_PASSWORD))
    assert SIS_PASSWORD not in repr(model)
    assert SIS_PASSWORD not in str(model.model_dump())
