"""QA T4: attendance detection follows Asia/Beirut across the end of daylight saving time.

Beirut leaves UTC+3 for UTC+2 at local midnight on Sunday 25 October 2026, so the Monday 08:00-09:30
class is 05:00-06:30 UTC on 19 October and 06:00-07:30 UTC on 26 October. The timetable is local
wall-clock time; detection must move with the clocks, never stay on a fixed UTC hour.
"""

from datetime import UTC, datetime

from tests.conftest import bearer, build_api, make_settings
from tests.fake_sis import FakeSIS


async def current_at(fake_sis: FakeSIS, now: datetime) -> dict:
    async for api in build_api(make_settings(), fake_sis, now=now):
        await api.onboard()
        response = await api.client.get(
            "/api/attendance/current", headers=bearer(api.sis.instructor_token("I1"))
        )
        assert response.status_code == 200, response.text
        return dict(response.json())
    raise AssertionError("no app")


async def test_summer_time_monday_class_starts_at_05_utc(fake_sis: FakeSIS) -> None:
    body = await current_at(fake_sis, datetime(2026, 10, 19, 5, 30, tzinfo=UTC))
    assert body["session"] is not None
    assert body["session"]["start_time"] == "08:00"
    assert body["session"]["starts_at"].startswith("2026-10-19T05:00:00")


async def test_after_the_clocks_change_the_same_utc_hour_is_before_class(fake_sis: FakeSIS) -> None:
    body = await current_at(fake_sis, datetime(2026, 10, 26, 5, 30, tzinfo=UTC))
    assert body["session"] is None


async def test_winter_time_monday_class_starts_at_06_utc(fake_sis: FakeSIS) -> None:
    body = await current_at(fake_sis, datetime(2026, 10, 26, 6, 30, tzinfo=UTC))
    assert body["session"] is not None
    assert body["session"]["start_time"] == "08:00"
    assert body["session"]["starts_at"].startswith("2026-10-26T06:00:00")


async def test_the_local_day_turns_at_local_midnight_after_the_change(fake_sis: FakeSIS) -> None:
    async for api in build_api(
        make_settings(), fake_sis, now=datetime(2026, 10, 25, 22, 30, tzinfo=UTC)
    ):
        await api.onboard()
        today = await api.client.get(
            "/api/dashboard/today", headers=bearer(api.sis.instructor_token("I1"))
        )
        assert today.status_code == 200, today.text
        assert today.json()["date"] == "2026-10-26"  # 00:30 on Monday in Beirut (UTC+2)
