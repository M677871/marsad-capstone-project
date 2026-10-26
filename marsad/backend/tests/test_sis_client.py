"""sis_client unit tests: headers, caching, error mapping, and contract validation."""

import httpx
import pytest
import respx

from app.core.sis_client import (
    SISClient,
    SISContractError,
    SISResponseError,
    SISUnavailableError,
)
from tests.fake_sis import FAKE_SIS_URL, SERVICE_KEY, FakeSIS


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def make_client(transport: httpx.AsyncBaseTransport, clock: Clock | None = None) -> SISClient:
    return SISClient(
        base_url=FAKE_SIS_URL,
        service_key=SERVICE_KEY,
        timeout_seconds=5,
        public_key_ttl_seconds=60,
        public_key_refetch_min_seconds=10,
        max_concurrent_requests=4,
        transport=transport,
        clock=clock or Clock(),
    )


async def test_reads_send_the_service_key_and_parse_the_contract(fake_sis: FakeSIS) -> None:
    client = make_client(fake_sis.transport())
    university = await client.get_university("U1")
    assert university.name == "Fake University"
    assert (await client.get_roster("S1")) == ["ST1", "ST2"]
    schedule = await client.get_schedule("S3")
    assert [s.day_of_week for s in schedule] == ["Tuesday", "Thursday"]
    assert schedule[0].start_time.isoformat() == "11:00:00"
    semesters = await client.list_semesters("U1")
    assert semesters[0].start_date.isoformat() == "2026-09-14"
    await client.aclose()


async def test_wrong_service_key_surfaces_as_response_error(fake_sis: FakeSIS) -> None:
    client = SISClient(
        base_url=FAKE_SIS_URL,
        service_key="not-the-right-key-not-the-right-key!!",
        timeout_seconds=5,
        public_key_ttl_seconds=60,
        public_key_refetch_min_seconds=10,
        max_concurrent_requests=4,
        transport=fake_sis.transport(),
    )
    with pytest.raises(SISResponseError) as caught:
        await client.list_students("U1")
    assert caught.value.status_code == 401
    assert caught.value.code == "unauthorized"
    await client.aclose()


async def test_public_key_is_cached_and_refetch_is_rate_limited(fake_sis: FakeSIS) -> None:
    clock = Clock()
    client = make_client(fake_sis.transport(), clock)
    first = await client.get_public_key()
    assert "BEGIN PUBLIC KEY" in first
    await client.get_public_key()
    assert fake_sis.public_key_calls == 1  # cached

    fake_sis.rotate_keys()
    assert await client.get_public_key(force_refresh=True) == first  # too soon to refetch
    assert fake_sis.public_key_calls == 1

    clock.now += 11
    rotated = await client.get_public_key(force_refresh=True)
    assert rotated == fake_sis.public_key != first
    assert fake_sis.public_key_calls == 2

    clock.now += 61  # TTL expired
    await client.get_public_key()
    assert fake_sis.public_key_calls == 3
    await client.aclose()


async def test_cached_public_key_survives_an_sis_outage(fake_sis: FakeSIS) -> None:
    clock = Clock()
    client = make_client(fake_sis.transport(), clock)
    key = await client.get_public_key()
    fake_sis.down = True
    clock.now += 1000
    assert await client.get_public_key() == key
    await client.aclose()

    cold = make_client(fake_sis.transport())
    with pytest.raises(SISUnavailableError):
        await cold.get_public_key()
    await cold.aclose()


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(503, text="down"), SISUnavailableError),
        (httpx.Response(200, text="<html>not json</html>"), SISContractError),
        (httpx.Response(200, json={"id": "U1"}), SISContractError),  # missing required fields
        (
            httpx.Response(404, json={"error": {"code": "not_found", "message": "nope"}}),
            SISResponseError,
        ),
    ],
)
async def test_error_mapping(response: httpx.Response, error: type[Exception]) -> None:
    router = respx.Router(base_url=FAKE_SIS_URL)
    router.get("/universities/U1").mock(return_value=response)
    client = make_client(httpx.MockTransport(router.handler))
    with pytest.raises(error):
        await client.get_university("U1")
    await client.aclose()


async def test_timeouts_and_connection_errors_are_unavailable() -> None:
    router = respx.Router(base_url=FAKE_SIS_URL)
    router.get("/universities/U1").mock(side_effect=httpx.ReadTimeout("slow"))
    router.get("/universities/U2").mock(side_effect=httpx.ConnectError("refused"))
    client = make_client(httpx.MockTransport(router.handler))
    with pytest.raises(SISUnavailableError, match="timed out"):
        await client.get_university("U1")
    with pytest.raises(SISUnavailableError, match="unreachable"):
        await client.get_university("U2")
    await client.aclose()


async def test_drop_sends_service_key_and_acting_user_token_with_escaped_ids() -> None:
    router = respx.Router(base_url=FAKE_SIS_URL)
    # Match on the raw URL: respx compares decoded paths, where %2F would look like a slash.
    route = router.delete(url__startswith=f"{FAKE_SIS_URL}/sections/").mock(
        return_value=httpx.Response(200, json={"success": True})
    )
    client = make_client(httpx.MockTransport(router.handler))
    await client.drop_enrollment("S/1", "ST 1", acting_user_token="user-token")
    request = route.calls.last.request
    assert request.url.raw_path == b"/sections/S%2F1/roster/ST%201"
    assert request.headers["x-service-key"] == SERVICE_KEY
    assert request.headers["authorization"] == "Bearer user-token"
    await client.aclose()


async def test_drop_raises_unless_the_sis_confirms() -> None:
    router = respx.Router(base_url=FAKE_SIS_URL)
    router.delete("/sections/S1/roster/ST1").mock(
        return_value=httpx.Response(200, json={"success": False})
    )
    router.delete("/sections/S1/roster/ST2").mock(
        return_value=httpx.Response(
            403, json={"error": {"code": "forbidden", "message": "Not assigned"}}
        )
    )
    client = make_client(httpx.MockTransport(router.handler))
    with pytest.raises(SISContractError):
        await client.drop_enrollment("S1", "ST1", acting_user_token="t")
    with pytest.raises(SISResponseError) as caught:
        await client.drop_enrollment("S1", "ST2", acting_user_token="t")
    assert caught.value.message == "Not assigned"
    await client.aclose()


async def test_health_check(fake_sis: FakeSIS) -> None:
    client = make_client(fake_sis.transport())
    assert await client.check_health() is True
    fake_sis.down = True
    assert await client.check_health() is False
    await client.aclose()
