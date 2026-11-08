"""The only code that talks to the SIS (root CLAUDE.md §1): the client and the narrow ports
features depend on."""

from app.core.sis_client.client import (
    SISAssignedSection,
    SISClient,
    SISContractError,
    SISCourse,
    SISError,
    SISInstructor,
    SISResponseError,
    SISScheduleEntry,
    SISSection,
    SISSemester,
    SISStudent,
    SISUnavailableError,
    SISUniversity,
    SISUserInfo,
    SISUserInfoProfile,
    SISUserInfoUser,
)
from app.core.sis_client.login_client import SISLoginClient
from app.core.sis_client.ports import SISDirectory, SISRosterWriter

__all__ = [
    "SISAssignedSection",
    "SISClient",
    "SISContractError",
    "SISCourse",
    "SISDirectory",
    "SISError",
    "SISInstructor",
    "SISLoginClient",
    "SISResponseError",
    "SISRosterWriter",
    "SISScheduleEntry",
    "SISSection",
    "SISSemester",
    "SISStudent",
    "SISUnavailableError",
    "SISUniversity",
    "SISUserInfo",
    "SISUserInfoProfile",
    "SISUserInfoUser",
]
