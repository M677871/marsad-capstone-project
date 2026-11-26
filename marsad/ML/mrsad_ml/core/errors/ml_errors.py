class MrsadMLError(Exception):
    """Base class for every error this package raises."""


class ModelUnavailableError(MrsadMLError):
    """A model could not be loaded — a missing checkpoint, or one that does not match."""


class NoFaceError(MrsadMLError):
    """No usable face was found in an image."""


class MultipleFacesError(MrsadMLError):
    """More than one face was found where exactly one was required (spec §4.3 enrollment)."""

    def __init__(self, count: int) -> None:
        super().__init__(f"expected exactly one face, found {count}")
        self.count = count
