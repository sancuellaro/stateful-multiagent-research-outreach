"""Authentication and session security tests (PostgreSQL)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from multiagent_os.api.app import app
from multiagent_os.auth.cookies import REFRESH_COOKIE
from multiagent_os.auth.csrf import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from multiagent_os.auth.throttle import clear_throttle_state
from multiagent_os.core.config import get_settings
from multiagent_os.db.models import User
from multiagent_os.db.session import reset_engine_cache

pytestmark = pytest.mark.integration

_ORIGIN = {"Origin": "http://localhost:3000"}


def _cookie_values(client: TestClient, name: str) -> list[str]:
    return [cookie.value for cookie in client.cookies.jar if cookie.name == name]


def _csrf_token(client: TestClient) -> str:
    values = _cookie_values(client, CSRF_COOKIE_NAME)
    assert values
    return values[-1]


def _clear_cookies(client: TestClient, name: str) -> None:
    for cookie in list(client.cookies.jar):
        if cookie.name == name:
            client.cookies.delete(name, domain=cookie.domain, path=cookie.path)


def _csrf_headers(client: TestClient) -> dict[str, str]:
    return {CSRF_HEADER_NAME: _csrf_token(client), **_ORIGIN}


@pytest.fixture
def client() -> TestClient:
    get_settings.cache_clear()
    reset_engine_cache()
    clear_throttle_state()
    return TestClient(app)


@pytest.fixture
def strong_password() -> str:
    return "Correct-Horse-123"


@pytest.fixture
def open_signup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIGNUP_MODE", "open")
    get_settings.cache_clear()


def _register_user(client: TestClient, email: str, password: str) -> None:
    client.cookies.set(CSRF_COOKIE_NAME, "bootstrap-csrf")
    response = client.post(
        "/auth/register",
        json={"email": email, "password": password},
        headers={CSRF_HEADER_NAME: "bootstrap-csrf", **_ORIGIN},
    )
    assert response.status_code == 200, response.text


def test_csrf_missing_gets_403(client: TestClient) -> None:
    response = client.post(
        "/auth/login",
        json={"email": "nobody@example.com", "password": "wrong-password-1"},
        headers=_ORIGIN,
    )
    assert response.status_code == 403


def test_development_allows_forwarded_localhost_origin(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    get_settings.cache_clear()
    client.cookies.set(CSRF_COOKIE_NAME, "bootstrap-csrf")
    response = client.post(
        "/auth/login",
        json={"email": "nobody@example.com", "password": "wrong-password-1"},
        headers={CSRF_HEADER_NAME: "bootstrap-csrf", "Origin": "http://localhost:47142"},
    )
    assert response.status_code == 401


def test_production_rejects_forwarded_localhost_origin(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    client.cookies.set(CSRF_COOKIE_NAME, "bootstrap-csrf")
    response = client.post(
        "/auth/login",
        json={"email": "nobody@example.com", "password": "wrong-password-1"},
        headers={CSRF_HEADER_NAME: "bootstrap-csrf", "Origin": "http://localhost:47142"},
    )
    assert response.status_code == 403
    get_settings.cache_clear()


def test_refresh_rotation(client: TestClient, open_signup: None, strong_password: str) -> None:
    email = f"rotate-{uuid.uuid4().hex[:8]}@example.com"
    _register_user(client, email, strong_password)
    first_refresh = _cookie_values(client, REFRESH_COOKIE)[-1]
    rotated = client.post("/auth/refresh", headers=_csrf_headers(client))
    assert rotated.status_code == 200
    second_refresh = _cookie_values(client, REFRESH_COOKIE)[-1]
    assert second_refresh != first_refresh


def test_reuse_revokes_family(client: TestClient, open_signup: None, strong_password: str) -> None:
    email = f"reuse-{uuid.uuid4().hex[:8]}@example.com"
    _register_user(client, email, strong_password)
    stolen = _cookie_values(client, REFRESH_COOKIE)[-1]
    client.post("/auth/refresh", headers=_csrf_headers(client))
    _clear_cookies(client, REFRESH_COOKIE)
    client.cookies.set(REFRESH_COOKIE, stolen, path="/")
    reuse = client.post("/auth/refresh", headers=_csrf_headers(client))
    assert reuse.status_code == 401


def test_suspended_blocked(
    client: TestClient,
    open_signup: None,
    strong_password: str,
    admin_engine: AsyncEngine,
) -> None:
    email = f"suspend-{uuid.uuid4().hex[:8]}@example.com"
    _register_user(client, email, strong_password)
    user_id = uuid.UUID(client.get("/auth/me").json()["user"]["id"])

    async def _suspend() -> None:
        async with AsyncSession(admin_engine) as session, session.begin():
            await session.execute(update(User).where(User.id == user_id).values(status="suspended"))

    import asyncio

    asyncio.run(_suspend())

    assert client.get("/auth/me").status_code == 403
    assert client.post("/auth/refresh", headers=_csrf_headers(client)).status_code == 403


def test_user_gets_403_on_admin_route(
    client: TestClient,
    open_signup: None,
    strong_password: str,
) -> None:
    email = f"user-{uuid.uuid4().hex[:8]}@example.com"
    _register_user(client, email, strong_password)
    assert client.get("/admin/ping").status_code == 403
