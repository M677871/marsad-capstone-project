"""Signing in: university users through the SIS, the Platform Admin locally. Passwords and the
admin token are handled here; the guards that check tokens are in app/shared/middleware/.
"""

from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.auth.dependencies.login_dependencies import (
        get_admin_login_limiter as get_admin_login_limiter,
    )
    from app.features.auth.dependencies.login_dependencies import (
        get_dummy_password_hash as get_dummy_password_hash,
    )
    from app.features.auth.dto.admin_auth_dto import AdminLoginRequest as AdminLoginRequest
    from app.features.auth.dto.admin_auth_dto import AdminTokenResponse as AdminTokenResponse
    from app.features.auth.dto.login_dto import LoginRequest as LoginRequest
    from app.features.auth.dto.login_dto import LoginResponse as LoginResponse
    from app.features.auth.routes.login_routes import admin_login_router as admin_login_router
    from app.features.auth.routes.login_routes import login_router as login_router
    from app.features.auth.services import login_service as login_service
    from app.features.auth.services import password_service as passwords
    from app.features.auth.services.login_service import LoginLimiters as LoginLimiters
    from app.features.auth.services.password_service import MAX_PASSWORD_BYTES as MAX_PASSWORD_BYTES
    from app.features.auth.services.password_service import hash_password as hash_password
    from app.features.auth.services.password_service import password_too_long as password_too_long
    from app.features.auth.services.password_service import verify_password as verify_password
    from app.features.auth.services.token_service import issue_admin_token as issue_admin_token

__all__ = [
    "MAX_PASSWORD_BYTES",
    "AdminLoginRequest",
    "AdminTokenResponse",
    "LoginLimiters",
    "LoginRequest",
    "LoginResponse",
    "admin_login_router",
    "get_admin_login_limiter",
    "get_dummy_password_hash",
    "hash_password",
    "issue_admin_token",
    "login_router",
    "login_service",
    "password_too_long",
    "passwords",
    "verify_password",
]

__getattr__ = lazy_exports(
    globals(),
    {
        "AdminLoginRequest": "app.features.auth.dto.admin_auth_dto:AdminLoginRequest",
        "AdminTokenResponse": "app.features.auth.dto.admin_auth_dto:AdminTokenResponse",
        "LoginLimiters": "app.features.auth.services.login_service:LoginLimiters",
        "LoginRequest": "app.features.auth.dto.login_dto:LoginRequest",
        "LoginResponse": "app.features.auth.dto.login_dto:LoginResponse",
        "MAX_PASSWORD_BYTES": "app.features.auth.services.password_service:MAX_PASSWORD_BYTES",
        "admin_login_router": "app.features.auth.routes.login_routes:admin_login_router",
        "get_admin_login_limiter": (
            "app.features.auth.dependencies.login_dependencies:get_admin_login_limiter"
        ),
        "get_dummy_password_hash": (
            "app.features.auth.dependencies.login_dependencies:get_dummy_password_hash"
        ),
        "hash_password": "app.features.auth.services.password_service:hash_password",
        "issue_admin_token": "app.features.auth.services.token_service:issue_admin_token",
        "login_router": "app.features.auth.routes.login_routes:login_router",
        "login_service": "app.features.auth.services.login_service",
        "password_too_long": "app.features.auth.services.password_service:password_too_long",
        "passwords": "app.features.auth.services.password_service",
        "verify_password": "app.features.auth.services.password_service:verify_password",
    },
)
