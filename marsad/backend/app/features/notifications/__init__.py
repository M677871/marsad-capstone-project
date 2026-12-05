from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.notifications.dependencies.notification_dependencies import (
        get_channels as get_channels,
    )
    from app.features.notifications.enums.notification_enums import (
        NotificationChannel as NotificationChannel,
    )
    from app.features.notifications.enums.notification_enums import (
        NotificationStatus as NotificationStatus,
    )
    from app.features.notifications.enums.notification_enums import (
        NotificationType as NotificationType,
    )
    from app.features.notifications.enums.notification_enums import RecipientType as RecipientType
    from app.features.notifications.models.notification_log import (
        NotificationLog as NotificationLog,
    )
    from app.features.notifications.routes import router as router
    from app.features.notifications.services import message_templates as templates
    from app.features.notifications.services import outbox_service as outbox
    from app.features.notifications.services.channel_service import Channel as Channel
    from app.features.notifications.services.channel_service import Channels as Channels
    from app.features.notifications.services.channel_service import DeliveryError as DeliveryError
    from app.features.notifications.services.channel_service import EmailChannel as EmailChannel
    from app.features.notifications.services.channel_service import (
        NotConfiguredError as NotConfiguredError,
    )
    from app.features.notifications.services.channel_service import (
        WhatsAppChannel as WhatsAppChannel,
    )
    from app.features.notifications.services.message_templates import Message as Message
    from app.features.notifications.services.message_templates import (
        absence_warning_instructor as absence_warning_instructor,
    )
    from app.features.notifications.services.message_templates import (
        absence_warning_student as absence_warning_student,
    )
    from app.features.notifications.services.message_templates import (
        drop_prompt_text as drop_prompt_text,
    )
    from app.features.notifications.services.message_templates import (
        drop_reminder_student as drop_reminder_student,
    )
    from app.features.notifications.services.message_templates import (
        exam_absence_instructor as exam_absence_instructor,
    )
    from app.features.notifications.services.message_templates import (
        exam_absence_student as exam_absence_student,
    )

__all__ = [
    "Channel",
    "Channels",
    "DeliveryError",
    "EmailChannel",
    "Message",
    "NotConfiguredError",
    "NotificationChannel",
    "NotificationLog",
    "NotificationStatus",
    "NotificationType",
    "RecipientType",
    "WhatsAppChannel",
    "absence_warning_instructor",
    "absence_warning_student",
    "drop_prompt_text",
    "drop_reminder_student",
    "exam_absence_instructor",
    "exam_absence_student",
    "get_channels",
    "outbox",
    "router",
    "templates",
]

__getattr__ = lazy_exports(
    globals(),
    {
        "Channel": "app.features.notifications.services.channel_service:Channel",
        "Channels": "app.features.notifications.services.channel_service:Channels",
        "DeliveryError": "app.features.notifications.services.channel_service:DeliveryError",
        "EmailChannel": "app.features.notifications.services.channel_service:EmailChannel",
        "Message": "app.features.notifications.services.message_templates:Message",
        "NotConfiguredError": (
            "app.features.notifications.services.channel_service:NotConfiguredError"
        ),
        "NotificationChannel": (
            "app.features.notifications.enums.notification_enums:NotificationChannel"
        ),
        "NotificationLog": "app.features.notifications.models.notification_log:NotificationLog",
        "NotificationStatus": (
            "app.features.notifications.enums.notification_enums:NotificationStatus"
        ),
        "NotificationType": "app.features.notifications.enums.notification_enums:NotificationType",
        "RecipientType": "app.features.notifications.enums.notification_enums:RecipientType",
        "WhatsAppChannel": "app.features.notifications.services.channel_service:WhatsAppChannel",
        "absence_warning_instructor": (
            "app.features.notifications.services.message_templates:absence_warning_instructor"
        ),
        "absence_warning_student": (
            "app.features.notifications.services.message_templates:absence_warning_student"
        ),
        "drop_prompt_text": (
            "app.features.notifications.services.message_templates:drop_prompt_text"
        ),
        "drop_reminder_student": (
            "app.features.notifications.services.message_templates:drop_reminder_student"
        ),
        "exam_absence_instructor": (
            "app.features.notifications.services.message_templates:exam_absence_instructor"
        ),
        "exam_absence_student": (
            "app.features.notifications.services.message_templates:exam_absence_student"
        ),
        "get_channels": (
            "app.features.notifications.dependencies.notification_dependencies:get_channels"
        ),
        "outbox": "app.features.notifications.services.outbox_service",
        "router": "app.features.notifications.routes:router",
        "templates": "app.features.notifications.services.message_templates",
    },
)
