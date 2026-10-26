"""Token verification: SIS RS256 tokens and Platform Admin HS256 tokens never interchange."""

import base64
import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.auth import issue_admin_token, verify_admin_token, verify_sis_token
from app.core.enums import Role
from app.core.errors import APIError
from app.core.sis_client import SISClient
from tests.fake_sis import FAKE_SIS_URL, SERVICE_KEY, FakeSIS, generate_keypair

ADMIN_SECRET = "admin-secret-0123456789abcdef0123456789abcdef"


def client_for(fake_sis: FakeSIS, *, refetch_min: float = 0) -> SISClient:
    return SISClient(
        base_url=FAKE_SIS_URL,
        service_key=SERVICE_KEY,
        timeout_seconds=5,
        public_key_ttl_seconds=3600,
        public_key_refetch_min_seconds=refetch_min,
        max_concurrent_requests=4,
        transport=fake_sis.transport(),
    )


async def verify(token: str, client: SISClient) -> object:
    return await verify_sis_token(token, client, issuer="mrsad-mock-sis", audience="mrsad")


async def test_valid_sis_token_yields_claims(fake_sis: FakeSIS) -> None:
    client = client_for(fake_sis)
    claims = await verify_sis_token(
        fake_sis.instructor_token(), client, issuer="mrsad-mock-sis", audience="mrsad"
    )
    assert claims.user_id == "USR-I1"
    assert claims.role is Role.INSTRUCTOR
    assert claims.university_id == "U1"
    assert claims.expires_at > datetime.now(UTC)
    await client.aclose()


@pytest.mark.parametrize(
    ("make_token", "code"),
    [
        (lambda s: s.token("USR-I1", "instructor", expires_in=-5), "token_expired"),
        (lambda s: s.token("USR-I1", "instructor", aud=["mock-sis"]), "invalid_token"),
        (lambda s: s.token("USR-I1", "instructor", iss="someone-else"), "invalid_token"),
        (lambda s: s.token("USR-I1", "superuser"), "invalid_token"),
        (lambda s: s.token("USR-I1", "instructor", sub="USR-OTHER"), "invalid_token"),
        (
            lambda s: s.token("USR-I1", "instructor", private_key=generate_keypair()[0]),
            "invalid_token",
        ),
        (lambda s: "not-a-jwt", "invalid_token"),
    ],
)
async def test_invalid_sis_tokens_are_rejected(
    fake_sis: FakeSIS, make_token: object, code: str
) -> None:
    client = client_for(fake_sis)
    with pytest.raises(APIError) as caught:
        await verify(make_token(fake_sis), client)  # type: ignore[operator]
    assert caught.value.status_code == 401
    assert caught.value.code == code
    await client.aclose()


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


async def test_algorithm_confusion_hs256_signed_with_public_key_is_rejected(
    fake_sis: FakeSIS,
) -> None:
    # PyJWT refuses to *create* this token, so an attacker would hand-craft it: HMAC-SHA256
    # keyed with the (public!) RSA key, hoping the verifier treats the PEM as a shared secret.
    now = int(datetime.now(UTC).timestamp())
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = _b64url(
        json.dumps(
            {
                "sub": "USR-DIR",
                "user_id": "USR-DIR",
                "role": "director",
                "university_id": "U1",
                "iss": "mrsad-mock-sis",
                "aud": ["mrsad"],
                "iat": now,
                "exp": now + 3600,
            }
        ).encode()
    )
    signing_input = f"{header}.{payload}".encode()
    signature = hmac.new(fake_sis.public_key.encode(), signing_input, hashlib.sha256).digest()
    forged = f"{header}.{payload}.{_b64url(signature)}"
    client = client_for(fake_sis)
    with pytest.raises(APIError) as caught:
        await verify(forged, client)
    assert caught.value.status_code == 401
    await client.aclose()


async def test_rotated_sis_key_is_picked_up_after_one_refetch(fake_sis: FakeSIS) -> None:
    client = client_for(fake_sis)
    await verify(fake_sis.student_token(), client)  # caches the original key
    fake_sis.rotate_keys()
    claims = await verify(fake_sis.student_token(), client)
    assert claims.user_id == "USR-ST1"  # type: ignore[attr-defined]
    assert fake_sis.public_key_calls == 2
    await client.aclose()


async def test_unreachable_sis_without_cached_key_is_503(fake_sis: FakeSIS) -> None:
    fake_sis.down = True
    client = client_for(fake_sis)
    with pytest.raises(APIError) as caught:
        await verify(fake_sis.student_token(), client)
    assert caught.value.status_code == 503
    await client.aclose()


async def test_admin_token_round_trip() -> None:
    admin_id = uuid.uuid4()
    token = issue_admin_token(admin_id, secret=ADMIN_SECRET, ttl_seconds=60)
    assert verify_admin_token(token, secret=ADMIN_SECRET) == admin_id


def test_admin_token_rejects_wrong_secret_expiry_and_scope() -> None:
    admin_id = uuid.uuid4()
    with pytest.raises(APIError):
        verify_admin_token(
            issue_admin_token(admin_id, secret=ADMIN_SECRET, ttl_seconds=60),
            secret="another-secret-0123456789abcdef0123456789",
        )
    with pytest.raises(APIError) as expired:
        verify_admin_token(
            issue_admin_token(admin_id, secret=ADMIN_SECRET, ttl_seconds=-1), secret=ADMIN_SECRET
        )
    assert expired.value.code == "token_expired"
    now = datetime.now(UTC)
    no_scope = jwt.encode(
        {
            "sub": str(admin_id),
            "iss": "mrsad",
            "aud": "mrsad-platform-admin",
            "iat": now,
            "exp": now + timedelta(minutes=1),
        },
        ADMIN_SECRET,
        algorithm="HS256",
    )
    with pytest.raises(APIError):
        verify_admin_token(no_scope, secret=ADMIN_SECRET)


async def test_the_two_token_types_never_interchange(fake_sis: FakeSIS) -> None:
    # An SIS token is refused by the admin verifier...
    with pytest.raises(APIError) as sis_as_admin:
        verify_admin_token(fake_sis.director_token(), secret=ADMIN_SECRET)
    assert sis_as_admin.value.status_code == 401
    # ...and an admin token is refused by the SIS verifier.
    client = client_for(fake_sis)
    admin_token = issue_admin_token(uuid.uuid4(), secret=ADMIN_SECRET, ttl_seconds=60)
    with pytest.raises(APIError) as admin_as_sis:
        await verify(admin_token, client)
    assert admin_as_sis.value.status_code == 401
    await client.aclose()
