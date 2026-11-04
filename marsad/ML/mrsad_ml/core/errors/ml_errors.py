"""Errors raised by the inference package.

These are deliberately plain exceptions: the package knows nothing about HTTP. The backend maps
them onto its own `{"error": {...}}` shape.
"""


class MrsadMLError(Exception):
    """Base class for every error this package raises."""


class ModelUnavailableError(MrsadMLError):
    """A model could not be loaded — a missing checkpoint, or one that does not match.

    Never caught and turned into a degraded result: if the model is not the model we think it
    is, every embedding it produces is wrong, so this always fails the request loudly.
    """


class NoFaceError(MrsadMLError):
    """No usable face was found in an image."""


class MultipleFacesError(MrsadMLError):
    """More than one face was found where exactly one was required (spec §4.3 enrollment)."""

    def __init__(self, count: int) -> None:
        super().__init__(f"expected exactly one face, found {count}")
        self.count = count
