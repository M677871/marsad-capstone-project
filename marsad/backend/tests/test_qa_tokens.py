"""QA T3: forged SIS tokens the existing token tests do not cover, checked through the API.

test_auth_tokens.py covers expiry, audience, issuer, role, sub/user_id, a foreign key, garbage,
HS256-with-the-public-key and key rotation. These add the unsigned "alg: none" token and tokens
missing a claim the verifier requires.
"""

import base64
import json
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest

from tests.conftest import Api, bearer
from tests.fake_sis import ISSUER


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _claims(**drop_or_set: Any) -> dict[str, Any]:
    now = datetime.now(UTC)
    claims: dict[str, Any] = {
        "sub": "USR-I1",
        "user_id": "USR-I1",
        "role": "instructor",
        "university_id": "U1",
        "iss": ISSUER,
        "aud": ["mock-sis", "mrsad"],
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
    }
    for name, value in drop_or_set.items():
        if value is None:
            claims.pop(name)
        else:
            claims[name] = value
    return claims


def unsigned(claims: dict[str, Any]) -> str:
    header = _b64url(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    return f"{header}.{_b64url(json.dumps(claims).encode())}."


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(lambda sis: unsigned(_claims()), id="alg-none"),
        pytest.param(lambda sis: unsigned(_claims(role="director")), id="alg-none-escalated"),
        pytest.param(
            lambda sis: jwt.encode(_claims(iat=None), sis.private_key, algorithm="RS256"),
            id="no-iat",
        ),
        pytest.param(
            lambda sis: jwt.encode(_claims(exp=None), sis.private_key, algorithm="RS256"),
            id="no-exp",
        ),
        pytest.param(
            lambda sis: jwt.encode(_claims(sub=None), sis.private_key, algorithm="RS256"),
            id="no-sub",
        ),
        pytest.param(
            lambda sis: jwt.encode(_claims(university_id=None), sis.private_key, algorithm="RS256"),
            id="no-university",
        ),
        pytest.param(
            lambda sis: jwt.encode(_claims(), sis.private_key, algorithm="RS512"),
            id="rs512-not-rs256",
        ),
    ],
)
async def test_a_forged_or_incomplete_sis_token_gets_nothing(api: Api, build: Any) -> None:
    await api.onboard()
    response = await api.client.get("/api/me", headers=bearer(build(api.sis)))
    assert response.status_code == 401, response.text
    assert response.json()["error"]["code"] == "invalid_token"


async def test_a_well_formed_token_for_a_university_that_is_not_onboarded_is_refused(
    api: Api,
) -> None:
    await api.onboard()
    token = api.sis.token("USR-DIR", "director", university_id="U-UNKNOWN")
    response = await api.client.get("/api/me", headers=bearer(token))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "university_not_onboarded"


async def test_a_deactivated_university_is_refused_at_once(api: Api) -> None:
    university_id = await api.onboard()
    headers = bearer(api.sis.director_token())
    assert (await api.client.get("/api/me", headers=headers)).status_code == 200

    admin = bearer(await api.admin_token())
    off = await api.client.patch(
        f"/api/admin/universities/{university_id}", json={"is_active": False}, headers=admin
    )
    assert off.status_code == 200, off.text

    response = await api.client.get("/api/me", headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "university_not_onboarded"
