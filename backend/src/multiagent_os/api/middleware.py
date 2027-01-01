"""HTTP middleware: request IDs, security headers, access logs."""

from __future__ import annotations

import re
import time
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from multiagent_os.core.logging import get_logger
from multiagent_os.core.request_context import (
    bind_run_id,
    clear_context,
    new_request_id,
    set_request_id,
)

log = get_logger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"
RUN_ID_HEADER = "X-Run-ID"

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{7,127}$")


def _valid_id(value: str | None) -> str | None:
    if value is None:
        return None
    candidate = value.strip()
    if _REQUEST_ID_RE.fullmatch(candidate):
        return candidate
    return None


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        clear_context()
        incoming = _valid_id(request.headers.get(REQUEST_ID_HEADER))
        request_id = incoming or new_request_id()
        set_request_id(request_id)
        request.state.request_id = request_id

        run_header = _valid_id(request.headers.get(RUN_ID_HEADER))
        bind_run_id(run_header)
        if run_header:
            request.state.run_id = run_header

        start = time.perf_counter()
        try:
            response = await call_next(request)
            duration_ms = int((time.perf_counter() - start) * 1000)
            log.info(
                "http_request",
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=duration_ms,
            )
            response.headers[REQUEST_ID_HEADER] = request_id
            return response
        finally:
            clear_context()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
        return response
