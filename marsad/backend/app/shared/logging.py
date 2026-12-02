import logging

QUIET_LOGGERS = ("httpx", "httpcore", "alembic.runtime.migration")


def quiet_third_party_loggers() -> None:
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
