"""Domain exceptions mapped to HTTP error envelope codes."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base application error with stable client-facing code."""

    code: str = "INTERNAL_ERROR"
    status_code: int = 500
    message: str = "An unexpected error occurred"

    def __init__(
        self,
        message: str | None = None,
        *,
        details: Any | None = None,
    ) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message
        self.details = details


class NotFoundError(AppError):
    code = "NOT_FOUND"
    status_code = 404
    message = "Not found"


class ForbiddenError(AppError):
    code = "FORBIDDEN"
    status_code = 403
    message = "Forbidden"


class CrossTenantAccessError(AppError):
    """Mask cross-tenant probing as not found."""

    code = "NOT_FOUND"
    status_code = 404
    message = "Not found"


class QuotaExceededError(AppError):
    code = "QUOTA_EXCEEDED"
    status_code = 402
    message = "Quota exceeded"


class ValidationFailedError(AppError):
    code = "VALIDATION_ERROR"
    status_code = 422
    message = "Validation failed"


class ConflictError(AppError):
    code = "CONFLICT"
    status_code = 409
    message = "Conflict"


class RateLimitedError(AppError):
    code = "RATE_LIMITED"
    status_code = 429
    message = "Rate limit exceeded"

    def __init__(
        self,
        message: str | None = None,
        *,
        retry_after: int,
        details: Any | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.retry_after = max(1, retry_after)


class UpstreamLLMError(AppError):
    code = "UPSTREAM_LLM_ERROR"
    status_code = 502
    message = "Upstream model provider failed"


class SafeFetchDenied(AppError):
    """Outbound fetch blocked (SSRF policy, robots, content-type, or size)."""

    code = "SAFE_FETCH_DENIED"
    status_code = 403
    message = "Fetch not allowed"
