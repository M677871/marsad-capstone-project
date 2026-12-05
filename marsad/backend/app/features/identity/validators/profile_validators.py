from __future__ import annotations

from typing import TYPE_CHECKING

from app.shared.errors import APIError
from app.shared.middleware.authenticate import Role

if TYPE_CHECKING:
    from app.features.sis import SISUserInfo
    from app.shared.middleware.authenticate import Principal


def require_director_userinfo(info: SISUserInfo, principal: Principal) -> None:
    """The SIS's userinfo must describe this session's director."""
    if info.user.id != principal.claims.user_id or info.user.role != Role.DIRECTOR.value:
        raise APIError(502, "sis_contract_error", "SIS userinfo does not match the session")
