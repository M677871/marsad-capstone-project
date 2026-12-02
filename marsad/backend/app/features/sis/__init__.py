"""The SIS integration: the only code that talks to the SIS (root CLAUDE.md §1)."""

from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.sis.dependencies.sis_dependencies import SIS as SIS
    from app.features.sis.dependencies.sis_dependencies import get_sis_client as get_sis_client
    from app.features.sis.dto.sis_contract_dto import SISAssignedSection as SISAssignedSection
    from app.features.sis.dto.sis_contract_dto import SISCourse as SISCourse
    from app.features.sis.dto.sis_contract_dto import SISInstructor as SISInstructor
    from app.features.sis.dto.sis_contract_dto import SISScheduleEntry as SISScheduleEntry
    from app.features.sis.dto.sis_contract_dto import SISSection as SISSection
    from app.features.sis.dto.sis_contract_dto import SISSemester as SISSemester
    from app.features.sis.dto.sis_contract_dto import SISStudent as SISStudent
    from app.features.sis.dto.sis_contract_dto import SISUniversity as SISUniversity
    from app.features.sis.dto.sis_contract_dto import SISUserInfo as SISUserInfo
    from app.features.sis.dto.sis_contract_dto import SISUserInfoProfile as SISUserInfoProfile
    from app.features.sis.dto.sis_contract_dto import SISUserInfoUser as SISUserInfoUser
    from app.features.sis.exceptions.sis_errors import SISContractError as SISContractError
    from app.features.sis.exceptions.sis_errors import SISError as SISError
    from app.features.sis.exceptions.sis_errors import SISResponseError as SISResponseError
    from app.features.sis.exceptions.sis_errors import SISUnavailableError as SISUnavailableError
    from app.features.sis.repositories.ports import SISDirectory as SISDirectory
    from app.features.sis.repositories.ports import SISRosterWriter as SISRosterWriter
    from app.features.sis.repositories.sis_client import SISClient as SISClient
    from app.features.sis.repositories.sis_login_client import SISLoginClient as SISLoginClient

__all__ = [
    "SIS",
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
    "get_sis_client",
]

__getattr__ = lazy_exports(
    globals(),
    {
        "SIS": "app.features.sis.dependencies.sis_dependencies:SIS",
        "SISAssignedSection": "app.features.sis.dto.sis_contract_dto:SISAssignedSection",
        "SISClient": "app.features.sis.repositories.sis_client:SISClient",
        "SISContractError": "app.features.sis.exceptions.sis_errors:SISContractError",
        "SISCourse": "app.features.sis.dto.sis_contract_dto:SISCourse",
        "SISDirectory": "app.features.sis.repositories.ports:SISDirectory",
        "SISError": "app.features.sis.exceptions.sis_errors:SISError",
        "SISInstructor": "app.features.sis.dto.sis_contract_dto:SISInstructor",
        "SISLoginClient": "app.features.sis.repositories.sis_login_client:SISLoginClient",
        "SISResponseError": "app.features.sis.exceptions.sis_errors:SISResponseError",
        "SISRosterWriter": "app.features.sis.repositories.ports:SISRosterWriter",
        "SISScheduleEntry": "app.features.sis.dto.sis_contract_dto:SISScheduleEntry",
        "SISSection": "app.features.sis.dto.sis_contract_dto:SISSection",
        "SISSemester": "app.features.sis.dto.sis_contract_dto:SISSemester",
        "SISStudent": "app.features.sis.dto.sis_contract_dto:SISStudent",
        "SISUnavailableError": "app.features.sis.exceptions.sis_errors:SISUnavailableError",
        "SISUniversity": "app.features.sis.dto.sis_contract_dto:SISUniversity",
        "SISUserInfo": "app.features.sis.dto.sis_contract_dto:SISUserInfo",
        "SISUserInfoProfile": "app.features.sis.dto.sis_contract_dto:SISUserInfoProfile",
        "SISUserInfoUser": "app.features.sis.dto.sis_contract_dto:SISUserInfoUser",
        "get_sis_client": "app.features.sis.dependencies.sis_dependencies:get_sis_client",
    },
)
