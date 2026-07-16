"""Custom exceptions and FastAPI exception handlers."""
from typing import Any, Dict, Optional

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AirLynkException(Exception):
    """Base application exception."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        code: str = "error",
        details: Optional[Any] = None,
    ):
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details
        super().__init__(message)


class NotFoundError(AirLynkException):
    def __init__(self, message: str = "Resource not found", details: Any = None):
        super().__init__(message, status.HTTP_404_NOT_FOUND, "not_found", details)


class UnauthorizedError(AirLynkException):
    def __init__(self, message: str = "Not authenticated", details: Any = None):
        super().__init__(message, status.HTTP_401_UNAUTHORIZED, "unauthorized", details)


class ForbiddenError(AirLynkException):
    def __init__(self, message: str = "Insufficient permissions", details: Any = None):
        super().__init__(message, status.HTTP_403_FORBIDDEN, "forbidden", details)


class ConflictError(AirLynkException):
    def __init__(self, message: str = "Conflict", details: Any = None):
        super().__init__(message, status.HTTP_409_CONFLICT, "conflict", details)


class ValidationError(AirLynkException):
    def __init__(self, message: str = "Validation error", details: Any = None):
        super().__init__(message, status.HTTP_422_UNPROCESSABLE_ENTITY, "validation_error", details)


class PaymentError(AirLynkException):
    def __init__(self, message: str = "Payment failed", details: Any = None):
        super().__init__(message, status.HTTP_402_PAYMENT_REQUIRED, "payment_error", details)


class SeatLockError(AirLynkException):
    def __init__(self, message: str = "Seat is not available", details: Any = None):
        super().__init__(message, status.HTTP_409_CONFLICT, "seat_lock_error", details)


def _error_body(
    message: str,
    code: str = "error",
    details: Any = None,
    status_code: int = 400,
) -> Dict[str, Any]:
    body: Dict[str, Any] = {
        "success": False,
        "error": {
            "code": code,
            "message": message,
            "status_code": status_code,
        },
    }
    if details is not None:
        body["error"]["details"] = details
    return body


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AirLynkException)
    async def airlynk_exception_handler(request: Request, exc: AirLynkException):
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(exc.message, exc.code, exc.details, exc.status_code),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(
                str(exc.detail),
                "http_error",
                status_code=exc.status_code,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_body(
                "Request validation failed",
                "validation_error",
                details=exc.errors(),
                status_code=422,
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        from app.core.config import settings

        details = str(exc) if settings.DEBUG else None
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_body(
                "Internal server error",
                "internal_error",
                details=details,
                status_code=500,
            ),
        )
