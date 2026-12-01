"""Send a failed notice once more, word for word, to the recipient's address on file today.

A notice that failed (a mail server down, the network gone, no address yet) is never retried by
itself: the §4.6 warning fires once, so a lost letter stays lost unless a person sends it again.
Retrying reuses the same log row, so the dedupe guarantee holds and the row ends `sent` or
`failed` with the real outcome, exactly as the first attempt would have.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit.models import ManualOverrideLog, NotificationLog
from app.core.enums import NotificationChannel, NotificationStatus
from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.core.notifications import outbox
from app.core.notifications.channels import Channels
from app.core.notifications.templates import Message
from app.features.notifications.repositories import notification_log_repository


async def retry(
    session: AsyncSession,
    principal: Principal,
    log_id: uuid.UUID,
    *,
    sessionmaker: async_sessionmaker[AsyncSession],
    channels: Channels,
) -> NotificationLog:
    """Claim the failed row, record who asked, deliver, and return the row's real outcome."""
    row = await notification_log_repository.visible_log(session, principal, log_id)
    if row is None:
        raise APIError(404, "notification_not_found", "No such notification")
    if row.status is not NotificationStatus.FAILED:
        raise APIError(
            409, "not_failed", f"Only a failed notice can be sent again; this one is {row.status}."
        )
    if row.subject is None or row.body is None:
        raise APIError(
            409,
            "message_not_kept",
            "This notice was recorded before Marsad kept the message text, so it cannot be sent "
            "again word for word.",
        )

    channel = channels.by_name(row.channel.value)
    if not channel.configured:
        raise APIError(
            409,
            "channel_not_configured",
            f"{channel.name} is not set up ({channel.missing()}), so retrying cannot deliver it.",
        )

    person = await notification_log_repository.recipient(
        session, row.recipient_type, row.recipient_id
    )
    address = None
    if person is not None:
        address = person.email if row.channel is NotificationChannel.EMAIL else person.phone
    if person is None or not address:
        raise APIError(
            409,
            "no_address",
            f"There is no {channel.name} address on file for this recipient. Add it in the SIS, "
            "then retry.",
        )

    previous_error = row.error
    claimed = await notification_log_repository.claim_failed(
        session, row.id, recipient_address=address
    )
    if not claimed:
        raise APIError(409, "not_failed", "This notice is already being sent again.")
    session.add(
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
        )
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
                message=Message(subject=row.subject, body=row.body),
            )
        ],
    )
    await session.refresh(row)
    return row
