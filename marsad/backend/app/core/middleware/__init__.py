"""Cross-cutting HTTP concerns, registered by `app.main.create_app` in a fixed order:
CORS, then the security headers (outermost), then the exception handlers."""

from app.core.middleware.cors import install_cors
from app.core.middleware.exception_handlers import install_error_handlers
from app.core.middleware.security_headers import SECURITY_HEADERS, SecurityHeadersMiddleware

__all__ = [
    "SECURITY_HEADERS",
    "SecurityHeadersMiddleware",
    "install_cors",
    "install_error_handlers",
]
