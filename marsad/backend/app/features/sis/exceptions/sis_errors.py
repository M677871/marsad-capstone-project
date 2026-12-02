"""Every way a call to the SIS can fail."""


class SISError(Exception):
    """Base class for every failure talking to the SIS."""


class SISUnavailableError(SISError):
    """The SIS could not be reached, timed out, or failed with a 5xx."""


class SISResponseError(SISError):
    """The SIS answered with a 4xx error."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(f"SIS returned {status_code} {code}: {message}")
        self.status_code = status_code
        self.code = code
        self.message = message


class SISContractError(SISError):
    """The SIS response did not match the documented contract."""
