"""Send a failed notice once more, word for word, to the recipient's address on file today.

A notice that failed (a mail server down, the network gone, no address yet) is never retried by
itself: the §4.6 warning fires once, so a lost letter stays lost unless a person sends it again.
Retrying reuses the same log row, so the dedupe guarantee holds and the row ends `sent` or
`failed` with the real outcome, exactly as the first attempt would have.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.audit import ManualOverrideLog, override_log_repository
from app.features.notifications.models.notification_log import NotificationLog
from app.features.notifications.repositories import notification_log_repository
from app.features.notifications.services import outbox_service as outbox
from app.features.notifications.services.channel_service import Channels
from app.features.notifications.services.message_templates import Message
from app.features.notifications.validators import (
    address_on_file,
    found_notice,
    kept_failed_message,
    require_claimed,
    require_configured,
)
from app.shared.middleware.authenticate import Principal


async def retry(
    session: AsyncSession,
    principal: Principal,
    log_id: uuid.UUID,
    *,
    sessionmaker: async_sessionmaker[AsyncSession],
    channels: Channels,
) -> NotificationLog:
    """Claim the failed row, record who asked, deliver, and return the row's real outcome."""
    row = found_notice(await notification_log_repository.visible_log(session, principal, log_id))
    subject, body = kept_failed_message(row)

    channel = channels.by_name(row.channel.value)
    require_configured(channel)

    person, address = address_on_file(
        await notification_log_repository.recipient(session, row.recipient_type, row.recipient_id),
        channel,
        row.channel,
    )

    previous_error = row.error
    require_claimed(
        await notification_log_repository.claim_failed(session, row.id, recipient_address=address)
    )
    override_log_repository.add(
        session,
        ManualOverrideLog(
            performed_by=principal.sis_user_id,
            performed_by_role=principal.role.value,
            action_type="notification_retry",
            target_record_id=str(row.id),
            details={
                "channel": row.channel.value,
                "type": row.type.value,
                "previous_error": previous_error,
            },
        ),
    )
    await session.commit()

    await outbox.deliver(
        sessionmaker,
        channels,
        [
            outbox.Queued(
                log_id=row.id,
                channel=row.channel,
                recipient=outbox.Recipient(
                    type=row.recipient_type,
                    id=person.id,
                    name=person.name,
                    email=person.email,
                    phone=person.phone,
                ),
                message=Message(subject=subject, body=body),
            )
        ],
    )
    await notification_log_repository.refresh(session, row)
    return row
