"""CSRF cookie helpers for FastAPI TestClient (httpx multiple-cookie safe)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from multiagent_os.auth.csrf import CSRF_COOKIE_NAME, CSRF_HEADER_NAME


def csrf_header_from_client(
    client: TestClient, *, origin: str = "http://localhost:3000"
) -> dict[str, str]:
    token = None
    for cookie in client.cookies.jar:
        if cookie.name == CSRF_COOKIE_NAME:
            token = cookie.value
    if token is None:
        token = "bootstrap-csrf"
    return {CSRF_HEADER_NAME: token, "Origin": origin}
