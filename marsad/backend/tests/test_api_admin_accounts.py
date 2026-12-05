"""Platform Admin accounts in Settings: partners, your own account, and what nobody may do.

Partners have exactly the same access as administrators. Any account may add a partner; an
account may change only itself; nothing changes or removes another account.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.admin import PlatformAccountKind
from app.shared.models_registry import PlatformAdmin
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, Api, bearer

Sessions = async_sessionmaker[AsyncSession]

PARTNER_EMAIL = "partner@agency.example"
PARTNER_PASSWORD = "a-long-partner-passphrase"


async def add_partner(
    api: Api,
    token: str,
    *,
    email: str = PARTNER_EMAIL,
    password: str = PARTNER_PASSWORD,
    name: str = "Rana Partner",
) -> dict[str, object]:
    response = await api.client.post(
        "/api/admin/accounts",
        headers=bearer(token),
        json={"email": email, "display_name": name, "password": password},
    )
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


async def sign_in(api: Api, email: str, password: str) -> str:
    response = await api.client.post(
        "/api/auth/login", json={"identifier": email, "password": password}
    )
    assert response.status_code == 200, response.text
    assert response.json()["kind"] == "admin"
    token: str = response.json()["access_token"]
    return token


async def test_the_list_shows_every_account_and_marks_yours(api: Api) -> None:
    token = await api.admin_token()
    response = await api.client.get("/api/admin/accounts", headers=bearer(token))
    assert response.status_code == 200
    [me] = response.json()
    assert me["email"] == ADMIN_EMAIL
    assert me["kind"] == "administrator"
    assert me["is_you"] is True
    assert me["added_by"] is None
    assert not {"password", "password_hash"} & set(me)


async def test_an_administrator_adds_a_partner_who_then_has_the_same_access(
    api: Api, sessionmaker: Sessions
) -> None:
    token = await api.admin_token()
    partner = await add_partner(api, token, email="  Partner@Agency.Example ")
    assert partner["email"] == PARTNER_EMAIL
    assert partner["kind"] == "partner"
    assert partner["added_by"] == ADMIN_EMAIL
    assert partner["is_you"] is False

    async with sessionmaker() as session:
        row = await session.scalar(
            select(PlatformAdmin).where(PlatformAdmin.email == PARTNER_EMAIL)
        )
        assert row is not None
        assert row.kind is PlatformAccountKind.PARTNER
        assert row.password_hash != PARTNER_PASSWORD
        assert row.password_changed_at is None

    partner_token = await sign_in(api, PARTNER_EMAIL, PARTNER_PASSWORD)
    universities = await api.client.get("/api/admin/universities", headers=bearer(partner_token))
    assert universities.status_code == 200
    onboard = await api.client.post(
        "/api/admin/universities",
        headers=bearer(partner_token),
        json={"sis_university_id": "U1", "timezone": "Asia/Beirut"},
    )
    assert onboard.status_code == 201, onboard.text

    # The same access includes adding partners.
    second = await add_partner(api, partner_token, email="second@agency.example", name="Sami")
    assert second["added_by"] == "Rana Partner"


async def test_a_partner_token_never_reaches_university_data(api: Api) -> None:
    await api.onboard()
    token = await api.admin_token()
    await add_partner(api, token)
    partner_token = await sign_in(api, PARTNER_EMAIL, PARTNER_PASSWORD)
    for path in ("/api/me", "/api/dashboard/today", "/api/sections", "/api/reports/history"):
        response = await api.client.get(path, headers=bearer(partner_token))
        assert response.status_code == 401, (path, response.status_code)


async def test_no_route_changes_or_removes_another_account(api: Api) -> None:
    token = await api.admin_token()
    partner = await add_partner(api, token)
    partner_token = await sign_in(api, PARTNER_EMAIL, PARTNER_PASSWORD)
    me = (await api.client.get("/api/admin/account", headers=bearer(token))).json()

    for caller, target in ((token, partner["id"]), (partner_token, me["id"])):
        for method in ("PATCH", "PUT", "DELETE"):
            response = await api.client.request(
                method,
                f"/api/admin/accounts/{target}",
                headers=bearer(caller),
                json={"display_name": "changed", "email": "taken@over.example"},
            )
            assert response.status_code in (404, 405), (method, response.status_code)
        password = await api.client.post(
            f"/api/admin/accounts/{target}/password",
            headers=bearer(caller),
            json={"current_password": "x", "new_password": "y" * 20},
        )
        assert password.status_code in (404, 405)

    # Your own account routes act on the caller only, whatever the body says.
    renamed = await api.client.patch(
        "/api/admin/account",
        headers=bearer(partner_token),
        json={"display_name": "Only me", "id": me["id"]},
    )
    assert renamed.status_code == 200
    assert renamed.json()["id"] == partner["id"]
    listing = (await api.client.get("/api/admin/accounts", headers=bearer(token))).json()
    names = {row["email"]: row["display_name"] for row in listing}
    assert names == {ADMIN_EMAIL: None, PARTNER_EMAIL: "Only me"}


async def test_an_email_already_in_use_is_refused(api: Api) -> None:
    await api.onboard()
    token = await api.admin_token()
    for email, code in (
        (ADMIN_EMAIL, "email_taken"),
        ("ST1@u1.example", "email_of_university_user"),
        ("i1@u1.example", "email_of_university_user"),
    ):
        response = await api.client.post(
            "/api/admin/accounts",
            headers=bearer(token),
            json={"email": email, "display_name": "X", "password": PARTNER_PASSWORD},
        )
        assert response.status_code == 409, (email, response.text)
        assert response.json()["error"]["code"] == code


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not-an-email", "display_name": "X", "password": PARTNER_PASSWORD},
        {"email": PARTNER_EMAIL, "display_name": "   ", "password": PARTNER_PASSWORD},
        {"email": PARTNER_EMAIL, "display_name": "X", "password": "short-pass"},
    ],
)
async def test_a_bad_partner_is_refused_without_echoing_the_password(
    api: Api, body: dict[str, str]
) -> None:
    token = await api.admin_token()
    response = await api.client.post("/api/admin/accounts", headers=bearer(token), json=body)
    assert response.status_code == 422
    assert body["password"] not in response.text


async def test_your_name_changes_freely_but_your_email_needs_your_password(api: Api) -> None:
    token = await api.admin_token()
    renamed = await api.client.patch(
        "/api/admin/account", headers=bearer(token), json={"display_name": "  Dana   Admin "}
    )
    assert renamed.status_code == 200
    assert renamed.json()["display_name"] == "Dana Admin"

    new_email = "dana@mrsad.example"
    for password in (None, "wrong-password-here"):
        refused = await api.client.patch(
            "/api/admin/account",
            headers=bearer(token),
            json={"email": new_email, "current_password": password},
        )
        assert refused.status_code == 403, refused.text
        assert refused.json()["error"]["code"] == "wrong_password"

    moved = await api.client.patch(
        "/api/admin/account",
        headers=bearer(token),
        json={"email": new_email, "current_password": ADMIN_PASSWORD},
    )
    assert moved.status_code == 200
    assert moved.json()["email"] == new_email
    await sign_in(api, new_email, ADMIN_PASSWORD)

    empty = await api.client.patch("/api/admin/account", headers=bearer(token), json={})
    assert empty.status_code == 422


async def test_changing_your_password_ends_your_older_sessions(api: Api) -> None:
    # PyJWT checks expiry and issue time against the real clock, so the test clock starts a little
    # in the past and steps forward without passing the real time.
    start = datetime.now(UTC) - timedelta(seconds=30)
    api.app.state.clock = lambda: start
    old_token = await api.admin_token()
    other_tab = await sign_in(api, ADMIN_EMAIL, ADMIN_PASSWORD)

    api.app.state.clock = lambda: start + timedelta(seconds=5)
    wrong = await api.client.post(
        "/api/admin/account/password",
        headers=bearer(old_token),
        json={"current_password": "not-my-password", "new_password": "a-brand-new-passphrase"},
    )
    assert wrong.status_code == 403

    changed = await api.client.post(
        "/api/admin/account/password",
        headers=bearer(old_token),
        json={"current_password": ADMIN_PASSWORD, "new_password": "a-brand-new-passphrase"},
    )
    assert changed.status_code == 200, changed.text
    fresh = changed.json()["access_token"]

    for stale in (old_token, other_tab):
        response = await api.client.get("/api/admin/account", headers=bearer(stale))
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "session_ended"
    mine = await api.client.get("/api/admin/account", headers=bearer(fresh))
    assert mine.status_code == 200, mine.text
    assert mine.json()["password_changed_at"] is not None

    refused = await api.client.post(
        "/api/auth/login", json={"identifier": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert refused.status_code == 401
    await sign_in(api, ADMIN_EMAIL, "a-brand-new-passphrase")


async def test_wrong_current_passwords_are_rate_limited(api: Api) -> None:
    token = await api.admin_token()
    for _ in range(api.settings.admin_login_max_failures):
        response = await api.client.post(
            "/api/admin/account/password",
            headers=bearer(token),
            json={"current_password": "guess-guess", "new_password": "a-brand-new-passphrase"},
        )
        assert response.status_code == 403
    blocked = await api.client.post(
        "/api/admin/account/password",
        headers=bearer(token),
        json={"current_password": ADMIN_PASSWORD, "new_password": "a-brand-new-passphrase"},
    )
    assert blocked.status_code == 429


async def test_university_tokens_cannot_reach_the_account_routes(api: Api) -> None:
    await api.onboard()
    for token in (api.sis.director_token(), api.sis.instructor_token()):
        for method, path in (
            ("GET", "/api/admin/accounts"),
            ("POST", "/api/admin/accounts"),
            ("GET", "/api/admin/account"),
            ("PATCH", "/api/admin/account"),
            ("POST", "/api/admin/account/password"),
        ):
            response = await api.client.request(method, path, headers=bearer(token), json={})
            assert response.status_code == 401, (method, path)
