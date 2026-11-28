from enum import StrEnum


class Role(StrEnum):
    DIRECTOR = "director"
    INSTRUCTOR = "instructor"
    STUDENT = "student"


class StudentStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class PlatformAccountKind(StrEnum):
    """A local Platform Admin account. Both kinds have exactly the same access; the kind only
    records how the account came to exist (the CLI, or added by another account in Settings)."""

    ADMINISTRATOR = "administrator"
    PARTNER = "partner"
