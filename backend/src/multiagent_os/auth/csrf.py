"""CSRF double-submit token and Origin validation."""

from __future__ import annotations

import secrets
from urllib.parse import urlparse

from fastapi import HTTPException, Request, status

from multiagent_os.core.config import get_settings

CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "x-csrf-token"

_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def _is_local_dev_origin(parsed_scheme: str, hostname: str | None) -> bool:
    return parsed_scheme in {"http", "https"} and hostname in {"localhost", "127.0.0.1"}


def _origin_allowed(request: Request) -> bool:
    settings = get_settings()
    expected = urlparse(settings.app_origin)
    origin = request.headers.get("origin") or request.headers.get("referer")
    if not origin:
        return False
    parsed = urlparse(origin)
    if parsed.scheme == expected.scheme and parsed.netloc == expected.netloc:
        return True
    local_hosts = {"localhost", "127.0.0.1"}
    expected_port = expected.port or (443 if expected.scheme == "https" else 80)
    parsed_port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if (
        parsed.scheme == expected.scheme
        and parsed.hostname in local_hosts
        and expected.hostname in local_hosts
        and parsed_port == expected_port
    ):
        return True
    # Port-forwarded local previews (for example localhost:47142) must still log in.
    return settings.app_env == "development" and _is_local_dev_origin(
        parsed.scheme, parsed.hostname
    )


def assert_csrf_if_unsafe(request: Request) -> None:
    if request.method not in _UNSAFE_METHODS:
        return
    path = request.url.path
    if path.endswith("/healthz") or path.startswith("/docs") or path.startswith("/openapi"):
        return
    if not _origin_allowed(request):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid origin")
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get(CSRF_HEADER_NAME)
    if not cookie_token or not header_token or cookie_token != header_token:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed")
