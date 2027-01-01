"""Uniform API error envelope and exception handlers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from multiagent_os.core.exceptions import AppError, CrossTenantAccessError
from multiagent_os.core.logging import get_logger
from multiagent_os.core.request_context import get_request_id, new_request_id
from multiagent_os.llm.usage import QuotaExceededError as LlmQuotaExceededError

log = get_logger(__name__)

_HTTP_STATUS_TO_CODE: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    402: "PAYMENT_REQUIRED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    502: "UPSTREAM_LLM_ERROR",
}


def error_envelope(
    *,
    code: str,
    message: str,
    request_id: str,
    details: Any | None = None,
) -> dict[str, Any]:
    error: dict[str, Any] = {
        "code": code,
        "message": message,
        "request_id": request_id,
    }
    if details is not None:
        error["details"] = details
    return {"error": error}


def _request_id_from(request: Request) -> str:
    state_id = getattr(request.state, "request_id", None)
    if isinstance(state_id, str) and state_id:
        return state_id
    ctx_id = get_request_id()
    return ctx_id or new_request_id()


def _normalize_detail(detail: Any) -> tuple[str, Any | None]:
    if isinstance(detail, str):
        return detail, None
    if isinstance(detail, dict):
        message = str(detail.get("message", detail.get("msg", "Request failed")))
        extras = {k: v for k, v in detail.items() if k not in {"message", "msg"}}
        return message, extras or None
    if isinstance(detail, list):
        return "Request failed", detail
    return "Request failed", None


def _response(
    *,
    status_code: int,
    code: str,
    message: str,
    request: Request,
    details: Any | None = None,
) -> JSONResponse:
    request_id = _request_id_from(request)
    headers = {"X-Request-ID": request_id}
    content = error_envelope(code=code, message=message, request_id=request_id, details=details)
    return JSONResponse(status_code=status_code, content=content, headers=headers)


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    log.warning(
        "app_error",
        code=exc.code,
        status_code=exc.status_code,
        error_message=exc.message,
    )
    response = _response(
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        request=request,
        details=exc.details,
    )
    retry_after = getattr(exc, "retry_after", None)
    if isinstance(retry_after, int) and retry_after > 0:
        response.headers["Retry-After"] = str(retry_after)
    return response


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    message, details = _normalize_detail(exc.detail)
    code = _HTTP_STATUS_TO_CODE.get(exc.status_code, "HTTP_ERROR")
    return _response(
        status_code=exc.status_code,
        code=code,
        message=message,
        request=request,
        details=details,
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return _response(
        status_code=422,
        code="VALIDATION_ERROR",
        message="Validation failed",
        request=request,
        details=exc.errors(),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled_exception", exc_info=exc)
    return _response(
        status_code=500,
        code="INTERNAL_ERROR",
        message="An unexpected error occurred",
        request=request,
    )


async def llm_quota_handler(request: Request, exc: LlmQuotaExceededError) -> JSONResponse:
    return _response(
        status_code=402,
        code="QUOTA_EXCEEDED",
        message=str(exc) or "Quota exceeded",
        request=request,
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(CrossTenantAccessError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(LlmQuotaExceededError, llm_quota_handler)  # type: ignore[arg-type]
    app.add_exception_handler(HTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_exception_handler)
