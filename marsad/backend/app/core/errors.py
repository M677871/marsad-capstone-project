"""Uniform error responses: every error body is `{"error": {"code", "message", "details"?}}`."""

import logging
import traceback
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class APIError(Exception):
    """An error that maps directly to an HTTP response."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        details: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers


def error_body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return {"error": error}


# Starlette registers handlers per exception class, so each handler only receives its own type.


async def _api_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    error = cast(APIError, exc)
    return JSONResponse(
        status_code=error.status_code,
        content=error_body(error.code, error.message, error.details),
        headers=error.headers,
    )


async def _validation_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    details = [
        {"path": ".".join(str(part) for part in err["loc"]), "message": err["msg"]}
        for err in cast(RequestValidationError, exc).errors()
    ]
    return JSONResponse(
        status_code=422,
        content=error_body("validation_error", "Request validation failed", details),
    )


async def _http_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    error = cast(StarletteHTTPException, exc)
    code = {404: "not_found", 405: "method_not_allowed"}.get(error.status_code, "http_error")
    return JSONResponse(
        status_code=error.status_code,
        content=error_body(code, str(error.detail)),
        headers=error.headers,
    )


def _data_free_description(exc: Exception) -> str | None:
    """A description of `exc` that carries no row data — or None if its text is safe to log.

    Two kinds of error quote the data they failed on. A database error includes Postgres's own
    DETAIL line (`Key (email)=(sara@...) already exists`) even with the engine's
    `hide_parameters`, and a validation error includes each rejected input value. For those,
    what an operator needs is where and what kind: the constraint, the SQLSTATE, the fields.
    """
    if isinstance(exc, DBAPIError):
        # Under the asyncpg dialect, `orig` is SQLAlchemy's adapted error and the driver's own
        # exception — the one naming the constraint — is its cause.
        driver = getattr(exc.orig, "__cause__", None) or exc.orig
        parts = [f"{type(exc).__name__} ({type(driver).__name__ if driver else 'no driver error'})"]
        for attribute in ("sqlstate", "constraint_name", "table_name", "column_name"):
            value = getattr(driver, attribute, None) or getattr(exc.orig, attribute, None)
            if value:
                parts.append(f"{attribute}={value}")
        return " ".join(parts)
    if isinstance(exc, ResponseValidationError | PydanticValidationError):
        problems = exc.errors()
        fields = sorted({".".join(str(p) for p in problem["loc"]) for problem in problems})
        kinds = sorted({str(problem["type"]) for problem in problems})
        return f"{type(exc).__name__}: {len(problems)} problem(s) in {fields} of kind {kinds}"
    return None


async def _unhandled_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    description = _data_free_description(exc)
    if description is None:
        # A programming error in our own code: its message and traceback are what fix it.
        logger.exception("Unhandled error", exc_info=exc)
    else:
        # Keep the stack — it says where — but not the message, which says what data.
        frames = "".join(traceback.format_tb(exc.__traceback__))
        logger.error("Unhandled error: %s\nTraceback (message withheld):\n%s", description, frames)
    return JSONResponse(status_code=500, content=error_body("internal_error", "Internal error"))


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(APIError, _api_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(Exception, _unhandled_error_handler)
