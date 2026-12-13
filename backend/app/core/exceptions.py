"""Typed domain exceptions and FastAPI error handlers."""

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class JarvisError(Exception):
    """Base application error serialized into a clean structured JSON envelope."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code
        self.details = details or {}


class ConfigurationError(JarvisError):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code = "configuration_error"


class AuthenticationError(JarvisError):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "authentication_error"


class AuthorizationError(JarvisError):
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "authorization_error"


class NotFoundError(JarvisError):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "not_found"


class ConflictError(JarvisError):
    status_code = status.HTTP_409_CONFLICT
    error_code = "conflict"


class ValidationFailedError(JarvisError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "validation_error"


class ExternalServiceError(JarvisError):
    status_code = status.HTTP_502_BAD_GATEWAY
    error_code = "external_service_error"


class ApprovalStateError(JarvisError):
    status_code = status.HTTP_409_CONFLICT
    error_code = "approval_state_error"


def build_error_payload(
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build consistent structured error response payload."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global FastAPI exception handlers so no unhandled trace leaks."""

    @app.exception_handler(JarvisError)
    async def handle_jarvis_error(_: Request, exc: JarvisError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.error("JarvisError [%s] %s: %s", exc.status_code, exc.error_code, exc.message)
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(exc.error_code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=build_error_payload(
                "validation_error",
                "Request validation failed.",
                {"fields": exc.errors()},
            ),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(
                "http_error",
                str(exc.detail),
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=build_error_payload(
                "internal_error",
                "An unexpected internal server error occurred.",
                {"type": type(exc).__name__},
            ),
        )
