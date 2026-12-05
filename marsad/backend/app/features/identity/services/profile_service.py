from app.features.identity.dto import (
    DirectorProfile,
    InstructorProfile,
    Profile,
    StudentProfile,
)
from app.features.identity.validators import require_director_userinfo
from app.features.sis import SISClient, SISError, SISUnavailableError
from app.shared.errors import APIError
from app.shared.middleware.authenticate import Principal


async def profile_of(principal: Principal, sis_client: SISClient) -> Profile:
    """Students and instructors from the local mirror; a director (no local row) from userinfo."""
    if principal.student is not None:
        return StudentProfile.model_validate(principal.student)
    if principal.instructor is not None:
        return InstructorProfile.model_validate(principal.instructor)
    try:
        info = await sis_client.get_userinfo(principal.token)
    except SISUnavailableError as exc:
        raise APIError(503, "sis_unavailable", "The SIS is unreachable") from exc
    except SISError as exc:
        raise APIError(502, "sis_error", "Could not load your profile from the SIS") from exc
    require_director_userinfo(info, principal)
    return DirectorProfile(name=info.profile.name if info.profile else None)
