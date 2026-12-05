"""Whether a notice can be sent again: each refusal is a 404 or a 409 that names the reason."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.features.notifications.enums.notification_enums import (
    NotificationChannel,
    NotificationStatus,
)
from app.shared.errors import APIError

if TYPE_CHECKING:
    from app.features.notifications.models.notification_log import NotificationLog
    from app.features.notifications.services.channel_service import Channel
    from app.features.reference import Instructor, Student


def found_notice(row: NotificationLog | None) -> NotificationLog:
    if row is None:
        raise APIError(404, "notification_not_found", "No such notification")
    return row


def kept_failed_message(row: NotificationLog) -> tuple[str, str]:
    """The failed notice's subject and body, word for word."""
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
    return row.subject, row.body


def require_configured(channel: Channel) -> None:
    if not channel.configured:
        raise APIError(
            409,
            "channel_not_configured",
            f"{channel.name} is not set up ({channel.missing()}), so retrying cannot deliver it.",
        )


def address_on_file(
    person: Student | Instructor | None, channel: Channel, kind: NotificationChannel
) -> tuple[Student | Instructor, str]:
    """The recipient and their address on this channel today."""
    address = None
    if person is not None:
        address = person.email if kind is NotificationChannel.EMAIL else person.phone
    if person is None or not address:
        raise APIError(
            409,
            "no_address",
            f"There is no {channel.name} address on file for this recipient. Add it in the SIS, "
            "then retry.",
        )
    return person, address


def require_claimed(claimed: bool) -> None:
    """Two retries at once: only the one that claimed the row sends."""
    if not claimed:
        raise APIError(409, "not_failed", "This notice is already being sent again.")
