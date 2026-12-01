"""Retrying a failed notice from the Notifications page (2026-11-30).

A retry sends the stored message word for word to the recipient's address on file now, on the same
log row, and records the real outcome. It is refused, and nothing is sent, unless the notice failed,
its message was kept, the channel is set up and an address exists.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import select

from app.core.enums import (
    NotificationChannel,
    NotificationStatus,
    NotificationType,
    RecipientType,
)
from app.core.notifications.channels import DeliveryError
from app.core.notifications.templates import Message
from app.models import Course, ManualOverrideLog, NotificationLog, Student
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_sis import FakeSIS

DAY = datetime(2026, 9, 21, 5, 30, tzinfo=UTC)
SUBJECT = "Attendance warning — CSIS222"
BODY = "Dear Sara Nassar, you have reached 3 absences in Data Structures (CSIS222)."


class Outbox:
    """Replaces the real channels' send: records each message, or fails or waits on request."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str, Message]] = []
        self.fail_with: str | None = None
        self.delay = 0.0

    def install(self, api: Api) -> None:
        for channel in api.app.state.channels:

            async def send(*, to: str, message: Message, name: str = channel.name) -> None:
                if self.delay:
                    await asyncio.sleep(self.delay)
                if self.fail_with:
                    raise DeliveryError(self.fail_with)
                self.sent.append((name, to, message))

            channel.send = send


@pytest.fixture
async def api(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    settings = make_settings(
        smtp_host="smtp.test",
        smtp_from="Marsad <marsad@test.example>",
        twilio_account_sid="AC-test",
        twilio_auth_token="token-test",
        twilio_whatsapp_from="+14155238886",
    )
    async for context in build_api(settings, fake_sis, now=DAY):
        await context.onboard()
        yield context


@pytest.fixture
def outbox(api: Api) -> Outbox:
    recorder = Outbox()
    recorder.install(api)
    return recorder


async def make_notice(
    api: Api,
    *,
    channel: NotificationChannel = NotificationChannel.EMAIL,
    status: NotificationStatus = NotificationStatus.FAILED,
    subject: str | None = SUBJECT,
    body: str | None = BODY,
    course_code: str = "CSIS222",
) -> uuid.UUID:
    """A notice about student S001, as the outbox would have written it, already attempted."""
    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == course_code))
        student = await session.scalar(select(Student).where(Student.student_number == "S001"))
        assert course is not None
        assert student is not None
        row = NotificationLog(
            recipient_type=RecipientType.STUDENT,
            recipient_id=student.id,
            recipient_address=student.email if channel is NotificationChannel.EMAIL else None,
            channel=channel,
            type=NotificationType.ABSENCE_WARNING,
            status=status,
            error="SMTP refused the message: getaddrinfo failed" if status == "failed" else None,
            dedupe_key=f"test:{uuid.uuid4()}",
            related_course_id=course.id,
            related_student_id=student.id,
            subject=subject,
            body=body,
        )
        session.add(row)
        await session.commit()
        return row.id


async def row_of(api: Api, log_id: uuid.UUID) -> NotificationLog:
    async with api.app.state.db.sessionmaker() as session:
        row = await session.get(NotificationLog, log_id)
        assert row is not None
        return row


async def student_email(api: Api) -> str:
    async with api.app.state.db.sessionmaker() as session:
        student = await session.scalar(select(Student).where(Student.student_number == "S001"))
        assert student is not None
        return student.email


async def retry(api: Api, log_id: uuid.UUID, token: str | None = None) -> Any:
    return await api.client.post(
        f"/api/notifications/{log_id}/retry",
        headers=bearer(token or api.sis.instructor_token("I1")),
    )


async def test_a_failed_email_is_sent_again_word_for_word(api: Api, outbox: Outbox) -> None:
    log_id = await make_notice(api)

    response = await retry(api, log_id)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "sent"
    assert body["error"] is None
    assert body["sent_at"] is not None
    assert body["retryable"] is False
    assert outbox.sent == [("email", await student_email(api), Message(SUBJECT, BODY))]

    async with api.app.state.db.sessionmaker() as session:
        audit = await session.scalar(
            select(ManualOverrideLog).where(ManualOverrideLog.target_record_id == str(log_id))
        )
        rows = list(await session.scalars(select(NotificationLog)))
    assert audit is not None
    assert audit.action_type == "notification_retry"
    assert audit.performed_by == "USR-I1"
    assert audit.details["previous_error"] == "SMTP refused the message: getaddrinfo failed"
    assert len(rows) == 1, "a retry reuses the row; it never adds a second notice"


async def test_a_retry_that_fails_again_records_the_new_reason(api: Api, outbox: Outbox) -> None:
    log_id = await make_notice(api)
    outbox.fail_with = "SMTP refused the message: mailbox unavailable"

    response = await retry(api, log_id)

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "failed"
    assert response.json()["retryable"] is True
    row = await row_of(api, log_id)
    assert row.status is NotificationStatus.FAILED
    assert row.error == "SMTP refused the message: mailbox unavailable"
    assert row.sent_at is None


async def test_the_address_on_file_now_is_used(api: Api, outbox: Outbox) -> None:
    """A recipient whose address was corrected in the SIS gets the retry at the new address."""
    log_id = await make_notice(api)
    async with api.app.state.db.sessionmaker() as session:
        student = await session.scalar(select(Student).where(Student.student_number == "S001"))
        assert student is not None
        student.email = "sara.new@test.example"
        await session.commit()

    response = await retry(api, log_id)

    assert response.status_code == 200, response.text
    assert response.json()["recipient_address"] == "sara.new@test.example"
    assert outbox.sent[0][1] == "sara.new@test.example"


async def test_only_a_failed_notice_can_be_retried(api: Api, outbox: Outbox) -> None:
    for status in (NotificationStatus.SENT, NotificationStatus.PENDING):
        log_id = await make_notice(api, status=status)
        response = await retry(api, log_id)
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "not_failed"
        assert (await row_of(api, log_id)).status is status
    assert outbox.sent == []


async def test_a_notice_without_its_message_cannot_be_retried(api: Api, outbox: Outbox) -> None:
    log_id = await make_notice(api, subject=None, body=None)

    listed = await api.client.get(
        "/api/notifications", headers=bearer(api.sis.instructor_token("I1"))
    )
    response = await retry(api, log_id)

    assert [row["retryable"] for row in listed.json()] == [False]
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "message_not_kept"
    assert (await row_of(api, log_id)).status is NotificationStatus.FAILED
    assert outbox.sent == []


async def test_an_unconfigured_channel_is_refused(fake_sis: FakeSIS) -> None:
    async for api in build_api(make_settings(), fake_sis, now=DAY):
        await api.onboard()
        recorder = Outbox()
        recorder.install(api)
        log_id = await make_notice(api, channel=NotificationChannel.WHATSAPP)

        response = await retry(api, log_id)

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "channel_not_configured"
        assert "TWILIO_ACCOUNT_SID" in response.json()["error"]["message"]
        row = await row_of(api, log_id)
        assert row.status is NotificationStatus.FAILED
        assert row.error == "SMTP refused the message: getaddrinfo failed"
        assert recorder.sent == []


async def test_no_address_on_file_is_refused(api: Api, outbox: Outbox) -> None:
    """S001 has no phone number in the SIS, so a WhatsApp retry has nowhere to go."""
    log_id = await make_notice(api, channel=NotificationChannel.WHATSAPP)

    response = await retry(api, log_id)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "no_address"
    assert (await row_of(api, log_id)).status is NotificationStatus.FAILED
    assert outbox.sent == []


async def test_a_retry_is_scoped_like_the_log(api: Api, outbox: Outbox) -> None:
    log_id = await make_notice(api)

    other_instructor = await retry(api, log_id, api.sis.instructor_token("I2"))
    student = await retry(api, log_id, api.sis.student_token(1))
    unknown = await retry(api, uuid.uuid4())

    assert other_instructor.status_code == 404
    assert student.status_code in (401, 403)
    assert unknown.status_code == 404
    assert outbox.sent == []

    director = await retry(api, log_id, api.sis.director_token())
    assert director.status_code == 200, director.text
    assert director.json()["status"] == "sent"


async def test_two_retries_at_once_send_once(api: Api, outbox: Outbox) -> None:
    log_id = await make_notice(api)
    outbox.delay = 0.2

    first, second = await asyncio.gather(retry(api, log_id), retry(api, log_id))

    assert sorted([first.status_code, second.status_code]) == [200, 409]
    assert len(outbox.sent) == 1
    assert (await row_of(api, log_id)).status is NotificationStatus.SENT


async def test_queued_notices_keep_their_message(api: Api, outbox: Outbox) -> None:
    """The outbox stores what it will send, so a retry later has the very same words."""
    from app.core.notifications import outbox as notifications

    async with api.app.state.db.sessionmaker() as session:
        student = await session.scalar(select(Student).where(Student.student_number == "S001"))
        assert student is not None
        queued = await notifications.queue(
            session,
            type_=NotificationType.DROP_REMINDER,
            recipient=notifications.Recipient(
                type=RecipientType.STUDENT,
                id=student.id,
                name=student.name,
                email=student.email,
                phone=student.phone,
            ),
            message=Message("Attendance reminder", "Dear Sara, you have reached 6 absences."),
            scope="kept-message-test",
        )
        await session.commit()
        rows = [await session.get(NotificationLog, item.log_id) for item in queued]
    assert [(row.subject, row.body) for row in rows if row] == [
        ("Attendance reminder", "Dear Sara, you have reached 6 absences."),
    ] * 2
