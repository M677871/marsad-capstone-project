"""The Phase 10 security review, as tests that keep failing if the posture ever regresses.

Each section is one claim from the review (docs/ARCHITECTURE.md §10):

* the admin login limiter still blocks, recovers, and cannot be used to exhaust memory;
* only allowlisted browser origins may call the API **or open its WebSockets**;
* camera pairing — the one unauthenticated endpoint that does expensive work — is capped per
  client and no longer stalls the event loop;
* tokens, passwords and personal data do not reach the application log;
* every route requires a login except a short, explicit public list.
"""

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import pytest
from fastapi.exceptions import ResponseValidationError
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from starlette.websockets import WebSocketDisconnect

from app.core.auth import FailureRateLimiter, passwords
from app.core.enums import NotificationType
from app.core.middleware.exception_handlers import _unhandled_error_handler
from app.core.notifications import outbox as notifications
from app.core.notifications.channels import Channels
from app.core.notifications.templates import Message
from app.main import QUIET_LOGGERS
from app.models import University
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, Api, bearer, build_api, make_settings
from tests.fake_inference import StubInferencePool
from tests.fake_sis import FakeSIS
from tests.test_api_exams import EXAM_TIME, start_exam
from tests.test_notifications import recipient

UI_ORIGIN = "http://localhost:5174"
FOREIGN_ORIGIN = "https://evil.example"


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


# -- the admin login limiter ------------------------------------------------------------------


def test_the_limiter_blocks_at_the_threshold_and_recovers_when_the_window_passes() -> None:
    clock = Clock()
    limiter = FailureRateLimiter(3, 60, clock=clock)
    for _ in range(3):
        assert not limiter.is_blocked("ip|admin")
        limiter.record_failure("ip|admin")
    assert limiter.is_blocked("ip|admin")

    clock.now += 61  # every failure is now older than the window
    assert not limiter.is_blocked("ip|admin")


def test_the_window_slides_rather_than_resetting_all_at_once() -> None:
    clock = Clock()
    limiter = FailureRateLimiter(2, 60, clock=clock)
    limiter.record_failure("k")
    clock.now += 40
    limiter.record_failure("k")
    assert limiter.is_blocked("k")
    clock.now += 21  # the FIRST failure has aged out, the second has not
    assert not limiter.is_blocked("k")
    limiter.record_failure("k")
    assert limiter.is_blocked("k")


def test_keys_are_independent() -> None:
    limiter = FailureRateLimiter(1, 60, clock=Clock())
    limiter.record_failure("10.0.0.1|admin@x")
    assert limiter.is_blocked("10.0.0.1|admin@x")
    assert not limiter.is_blocked("10.0.0.2|admin@x")
    assert not limiter.is_blocked("10.0.0.1|other@x")


def test_checking_a_key_never_creates_one() -> None:
    """Otherwise every never-seen email tried against the admin login leaves an entry forever."""
    limiter = FailureRateLimiter(5, 60, clock=Clock())
    for n in range(1000):
        limiter.is_blocked(f"ip|ghost{n}@example.org")
    assert limiter.tracked_keys == 0


def test_a_key_whose_failures_have_aged_out_is_deleted() -> None:
    clock = Clock()
    limiter = FailureRateLimiter(5, 60, clock=clock)
    for n in range(100):
        limiter.record_failure(f"ip|ghost{n}@example.org")
    assert limiter.tracked_keys == 100
    clock.now += 61
    for n in range(100):
        limiter.is_blocked(f"ip|ghost{n}@example.org")
    assert limiter.tracked_keys == 0


def test_admit_counts_an_attempt_before_its_outcome_is_known() -> None:
    """A concurrent burst cannot all slip past the check before the first failure lands."""
    limiter = FailureRateLimiter(3, 60, clock=Clock())
    admitted = [limiter.admit("ip") for _ in range(10)]
    assert admitted == [True, True, True] + [False] * 7


async def test_a_burst_of_wrong_passwords_gets_the_allowance_and_no_more(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Found in Phase 10: the limiter was checked when a request arrived but only counted once
    bcrypt had answered, so attempts sent all at once all passed the check — twenty guesses got
    through a limit of five. An attempt now counts the moment it is admitted."""
    await api.admin_token()
    real_verify = passwords.verify_password

    def slow_verify(password: str, password_hash: str) -> bool:
        time.sleep(0.2)  # keep every attempt in flight at once, as a real burst would be
        return real_verify(password, password_hash)

    monkeypatch.setattr(
        "app.features.admin.controllers.admin_controller.verify_password", slow_verify
    )
    limit = api.settings.admin_login_max_failures
    burst = await asyncio.gather(
        *(
            api.client.post(
                "/api/admin/auth/login", json={"email": ADMIN_EMAIL, "password": f"wrong-{n}"}
            )
            for n in range(limit * 4)
        )
    )
    codes = [response.status_code for response in burst]
    assert codes.count(401) == limit, codes
    assert codes.count(429) == limit * 3, codes


async def test_a_successful_admin_login_clears_earlier_failures(api: Api) -> None:
    await api.admin_token()
    limit = api.settings.admin_login_max_failures
    for _ in range(limit - 1):
        wrong = await api.client.post(
            "/api/admin/auth/login", json={"email": ADMIN_EMAIL, "password": "wrong"}
        )
        assert wrong.status_code == 401
    ok = await api.client.post(
        "/api/admin/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert ok.status_code == 200
    # The count started again: a full allowance of mistakes is available before the lock.
    for _ in range(limit):
        wrong = await api.client.post(
            "/api/admin/auth/login", json={"email": ADMIN_EMAIL, "password": "wrong"}
        )
        assert wrong.status_code == 401
    blocked = await api.client.post(
        "/api/admin/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert blocked.status_code == 429


# -- CORS: HTTP ---------------------------------------------------------------------------------


async def test_the_ui_origin_is_allowed_to_call_the_api(api: Api) -> None:
    response = await api.client.options(
        "/api/me",
        headers={
            "Origin": UI_ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == UI_ORIGIN


async def test_a_foreign_origin_is_refused(api: Api) -> None:
    preflight = await api.client.options(
        "/api/me",
        headers={
            "Origin": FOREIGN_ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers

    simple = await api.client.get("/api/health", headers={"Origin": FOREIGN_ORIGIN})
    assert "access-control-allow-origin" not in simple.headers


async def test_every_kind_of_response_carries_the_security_headers(api: Api) -> None:
    expected = {
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "content-security-policy": "frame-ancestors 'none'",
        "referrer-policy": "no-referrer",
        "cache-control": "no-store",
    }
    responses = {
        "success": await api.client.get("/api/health"),
        "refusal": await api.client.get("/api/me"),
        "not found": await api.client.get("/api/no-such-route"),
        "preflight": await api.client.options(
            "/api/me", headers={"Origin": UI_ORIGIN, "Access-Control-Request-Method": "GET"}
        ),
    }
    for kind, response in responses.items():
        for name, value in expected.items():
            assert response.headers.get(name) == value, (kind, name)
    # Added, never duplicated or overriding what a route set itself.
    assert responses["refusal"].headers["www-authenticate"] == "Bearer"
    assert len(responses["success"].headers.get_list("cache-control")) == 1


@pytest.mark.parametrize(
    "value",
    ["*", "http://localhost:5174/", "http://localhost:5174/app", "localhost:5174", "ftp://x.org"],
)
def test_the_origin_list_accepts_exact_origins_only(value: str) -> None:
    """`*` would allow every origin; a slash or a path would silently never match."""
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        make_settings(cors_origins=[value])


def test_exact_origins_are_accepted() -> None:
    settings = make_settings(cors_origins="http://localhost:5174, https://mrsad.example.edu")
    assert settings.cors_origins == ["http://localhost:5174", "https://mrsad.example.edu"]


# -- CORS does not cover WebSockets, so the sockets check Origin themselves ----------------------


@pytest.fixture
async def ws_api(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, pooled=False):
        context.app.state.inference_pool = StubInferencePool()
        yield context


@pytest.fixture
def ws_client(ws_api: Api) -> Iterator[TestClient]:
    with TestClient(ws_api.app) as client:
        yield client


@pytest.mark.parametrize("path", ["/ws/events", "/ws/camera"])
def test_a_socket_from_a_foreign_page_is_refused_at_the_handshake(
    ws_client: TestClient, path: str
) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as refused,
        ws_client.websocket_connect(path, headers={"origin": FOREIGN_ORIGIN}),
    ):
        pass
    assert refused.value.code == 1008


@pytest.mark.parametrize("path", ["/ws/events", "/ws/camera"])
@pytest.mark.parametrize("origin", [UI_ORIGIN, None])
def test_the_ui_or_a_non_browser_client_gets_as_far_as_authentication(
    ws_client: TestClient, path: str, origin: str | None
) -> None:
    """Accepted at the handshake, then judged by its first message like any other client."""
    headers = {"origin": origin} if origin else {}
    with ws_client.websocket_connect(path, headers=headers) as socket:
        socket.send_json({"type": "nonsense"})
        reply = socket.receive_json()
    assert reply["type"] == "error"
    assert reply["code"] == "bad_auth"


# -- camera pairing -----------------------------------------------------------------------------


@pytest.fixture
async def pairing(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    settings = make_settings(camera_pair_max_failures=3, camera_pair_window_seconds=600)
    async for context in build_api(settings, fake_sis, now=EXAM_TIME):
        await context.onboard()
        yield context


async def issue_code(api: Api) -> tuple[str, str]:
    exam_id = (await start_exam(api))["exam"]["id"]
    issued = await api.client.post(
        f"/api/exams/{exam_id}/camera-codes",
        json={"label": "Back of hall"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert issued.status_code == 201, issued.text
    return exam_id, issued.json()["code"]


async def test_wrong_pairing_codes_are_capped_per_client(pairing: Api) -> None:
    _, code = await issue_code(pairing)
    for n in range(3):
        wrong = await pairing.client.post("/api/exams/pair", json={"code": f"WRONG{n:03d}"})
        assert wrong.status_code == 401
    blocked = await pairing.client.post("/api/exams/pair", json={"code": code})
    assert blocked.status_code == 429, "even the right code, once this client is over the cap"
    assert blocked.json()["error"]["code"] == "too_many_attempts"
    assert blocked.headers["retry-after"] == "600"


async def test_one_clients_failures_do_not_lock_out_another(pairing: Api) -> None:
    _, code = await issue_code(pairing)
    for n in range(3):
        await pairing.client.post("/api/exams/pair", json={"code": f"WRONG{n:03d}"})

    other = httpx.ASGITransport(app=pairing.app, client=("10.0.0.99", 5555))
    async with httpx.AsyncClient(transport=other, base_url="http://mrsad.test") as tablet:
        paired = await tablet.post("/api/exams/pair", json={"code": code})
    assert paired.status_code == 200, paired.text


async def test_a_successful_pairing_clears_earlier_mistakes(pairing: Api) -> None:
    _, code = await issue_code(pairing)
    for n in range(2):
        await pairing.client.post("/api/exams/pair", json={"code": f"WRONG{n:03d}"})
    assert (await pairing.client.post("/api/exams/pair", json={"code": code})).status_code == 200
    for n in range(3):
        wrong = await pairing.client.post("/api/exams/pair", json={"code": f"AGAIN{n:03d}"})
        assert wrong.status_code == 401, "a full allowance again after the success"


async def test_checking_pairing_codes_does_not_stall_other_requests(
    pairing: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Measured in Phase 10: done on the event loop, one wrong code at 4 live codes made an
    unrelated 7 ms request wait 1.4 s. Here each check is slowed to 0.4 s; an unrelated request
    sent meanwhile must still come straight back."""
    await issue_code(pairing)
    real_verify = passwords.verify_password

    def slow_verify(password: str, password_hash: str) -> bool:
        time.sleep(0.4)  # a blocking call, like bcrypt itself
        return real_verify(password, password_hash)

    monkeypatch.setattr(
        "app.features.proctoring.services.exam_service.verify_password", slow_verify
    )

    async def unrelated() -> float:
        await asyncio.sleep(0.05)  # let the pairing request start first
        started = time.perf_counter()
        response = await pairing.client.get("/api/me")  # no token: an immediate 401
        assert response.status_code == 401
        return time.perf_counter() - started

    pair_task = asyncio.create_task(
        pairing.client.post("/api/exams/pair", json={"code": "WRONGCODE"})
    )
    waited = await unrelated()
    assert (await pair_task).status_code == 401
    assert waited < 0.2, f"an unrelated request waited {waited:.2f}s behind a pairing check"


def test_the_camera_code_socket_message_is_capped_too(ws_api: Api, ws_client: TestClient) -> None:
    limit = ws_api.settings.camera_pair_max_failures
    for n in range(limit):
        with ws_client.websocket_connect("/ws/camera") as socket:
            socket.send_json({"type": "camera_code", "code": f"WRONG{n:03d}"})
            assert socket.receive_json()["code"] == "invalid_camera_code"
    with ws_client.websocket_connect("/ws/camera") as socket:
        socket.send_json({"type": "camera_code", "code": "ANYTHING"})
        assert socket.receive_json()["code"] == "too_many_attempts"


# -- nothing sensitive in the application log --------------------------------------------------


def test_http_client_request_lines_are_not_logged_at_info(api: Api) -> None:
    for name in QUIET_LOGGERS:
        assert logging.getLogger(name).getEffectiveLevel() >= logging.WARNING, name


async def test_sis_calls_leave_no_request_lines_in_the_log(
    api: Api, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    await api.onboard()  # a full sync: dozens of SIS requests, including every roster
    assert not [r for r in caplog.records if r.name.startswith(QUIET_LOGGERS)]


async def test_a_refused_delivery_keeps_the_address_out_of_the_log(
    sessionmaker: Any, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Mail servers and Twilio quote the recipient back when they refuse. That text belongs on
    the (access-controlled) log row, where an instructor can act on it — not in stdout."""
    address = "sara.nassar@canary.example"

    async def refuse(message: Any, **kwargs: Any) -> None:
        raise RuntimeError(f"550 5.1.1 <{address}>: Recipient address rejected")

    import aiosmtplib

    monkeypatch.setattr(aiosmtplib, "send", refuse)
    async with sessionmaker() as session:
        queued = await notifications.queue(
            session,
            type_=NotificationType.ABSENCE_WARNING,
            recipient=recipient(email=address, phone=None),
            message=Message(subject="Attendance warning", body="Dear Sara"),
            scope=f"leak-test:{uuid.uuid4()}",
        )
        await session.commit()

    caplog.set_level(logging.DEBUG)
    channels = Channels(make_settings(smtp_host="localhost", smtp_from="mrsad@example.com"))
    await notifications.deliver(sessionmaker, channels, queued)

    assert address not in caplog.text
    assert "Sara" not in caplog.text
    async with sessionmaker() as session:
        from sqlalchemy import select

        from app.models import NotificationLog

        rows = list(await session.scalars(select(NotificationLog)))
    assert any(address in (row.error or "") for row in rows), "the reason is kept on the row"


async def _duplicate_university(api: Api, value: str) -> IntegrityError:
    async with api.app.state.db.sessionmaker() as session:
        session.add(University(sis_university_id=value, timezone="UTC"))
        await session.commit()
    async with api.app.state.db.sessionmaker() as session:
        session.add(University(sis_university_id=value, timezone="UTC"))
        with pytest.raises(IntegrityError) as caught:
            await session.commit()
    return caught.value


async def test_the_engine_does_not_put_bound_values_into_errors(api: Api) -> None:
    error = await _duplicate_university(api, f"canary-{uuid.uuid4()}")
    assert "hidden due to hide_parameters" in str(error)


async def test_an_unhandled_database_error_is_logged_without_the_row_it_failed_on(
    api: Api, caplog: pytest.LogCaptureFixture
) -> None:
    """hide_parameters is not enough on its own: Postgres itself quotes the conflicting value in
    its DETAIL line ("Key (...)=(canary-...) already exists"), and that is part of the exception
    text. Found by this test in Phase 10; the handler now logs the constraint, not the text."""
    canary = f"canary-{uuid.uuid4()}"
    error = await _duplicate_university(api, canary)
    assert canary in str(error), "the premise: the raw exception text does carry the value"

    caplog.set_level(logging.DEBUG)
    response = await _unhandled_error_handler(None, error)  # type: ignore[arg-type]

    assert response.status_code == 500
    assert canary not in caplog.text
    assert "uq_universities_sis_university_id" in caplog.text, "enough to find the problem"
    assert "_duplicate_university" in caplog.text, "and where it happened"


async def test_an_unhandled_validation_error_is_logged_without_its_inputs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    error = ResponseValidationError(
        errors=[
            {
                "type": "string_type",
                "loc": ("response", "students", 0, "email"),
                "msg": "Input should be a valid string",
                "input": "sara.nassar@canary.example",
            }
        ]
    )
    caplog.set_level(logging.DEBUG)
    await _unhandled_error_handler(None, error)  # type: ignore[arg-type]
    assert "sara.nassar@canary.example" not in caplog.text
    assert "response.students.0.email" in caplog.text


# -- every route needs a login, except a short explicit list -----------------------------------

#: The ONLY routes reachable without a token. Anything new must either take a guard or be added
#: here deliberately, with a reason.
PUBLIC_ROUTES = {
    ("GET", "/api/health"),  # liveness, and reports no configuration beyond yes/no flags
    ("POST", "/api/admin/auth/login"),  # how a Platform Admin gets a token at all
    ("POST", "/api/auth/login"),  # the one-page login (2026-11-07): how anyone gets a token
    ("POST", "/api/exams/pair"),  # a tablet has no account; the code is the credential
}


async def test_every_route_refuses_a_caller_with_no_token_except_the_public_list(
    api: Api,
) -> None:
    """Behavioural on purpose: every path in the API's own schema is called with no credentials.
    A guard that exists but is not wired in, or a new route that forgot one, fails here."""
    schema = api.app.openapi()
    called: set[tuple[str, str]] = set()
    answered_without_login: dict[tuple[str, str], int] = {}
    for path, operations in schema["paths"].items():
        concrete = path
        for part in path.split("/"):
            if part.startswith("{") and part.endswith("}"):
                concrete = concrete.replace(part, str(uuid.uuid4()))
        for method in operations:
            key = (method.upper(), path)
            called.add(key)
            response = await api.client.request(method.upper(), concrete)
            if response.status_code != 401:
                answered_without_login[key] = response.status_code

    assert len(called) > 40, "the schema walk found the routes at all"
    assert set(answered_without_login) == PUBLIC_ROUTES, answered_without_login


async def test_the_api_documentation_is_not_published_in_production(fake_sis: FakeSIS) -> None:
    async for production in build_api(make_settings(environment="production"), fake_sis):
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert (await production.client.get(path)).status_code == 404, path


# -- health -------------------------------------------------------------------------------------


async def test_health_says_whether_each_channel_can_send_and_nothing_more(api: Api) -> None:
    body = (await api.client.get("/api/health")).json()
    assert body["checks"]["email"] == "not_configured"
    assert body["checks"]["whatsapp"] == "not_configured"
    text = str(body)
    assert "SMTP" not in text, "which settings are missing is not public"
    assert "TWILIO" not in text
