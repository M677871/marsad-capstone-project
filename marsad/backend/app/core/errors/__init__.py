"""The API's error type and its uniform body. The handlers that render it: core/middleware."""

from app.core.errors.api_error import APIError, error_body

__all__ = ["APIError", "error_body"]
