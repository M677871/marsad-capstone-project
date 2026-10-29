"""Third-party loggers held at WARNING, so their request lines never reach the application log."""

import logging

#: httpx and httpcore log one line per request at INFO. Every Mrsad→SIS call would then write its
#: full URL — including a student's id on a roster drop — to the application log, alongside
#: nothing an operator needs. Warnings (retries, connection trouble) still come through; the audit
#: trail for what was sent to whom is notifications_log and manual_override_log, not stdout.
#: The startup schema check reads Alembic's version table, and Alembic announces that at INFO
#: ("Context impl…", "Will assume transactional DDL") on every start, telling an operator nothing.
QUIET_LOGGERS = ("httpx", "httpcore", "alembic.runtime.migration")


def quiet_third_party_loggers() -> None:
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
