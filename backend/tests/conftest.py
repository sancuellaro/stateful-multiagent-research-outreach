"""Shared pytest fixtures."""

from __future__ import annotations

from collections.abc import Generator

import pytest

from multiagent_os.core.config import get_settings

pytest_plugins = ["tests.network_guard"]

_VALID_ENV: dict[str, str] = {
    "POSTGRES_HOST": "db",
    "POSTGRES_PORT": "5432",
    "POSTGRES_DB": "multiagent",
    "POSTGRES_SUPERUSER": "postgres",
    "POSTGRES_APP_USER": "multiagent_app",
    "DB_ADMIN_PASSWORD": "admin-secret-at-least-16-chars",
    "DB_APP_PASSWORD": "app-secret-at-least-16-chars-long",
    "DATABASE_URL": "postgresql+asyncpg://multiagent_app:app-secret-at-least-16-chars-long@db:5432/multiagent",
    "DATABASE_URL_SYNC": "postgresql+psycopg://multiagent_app:app-secret-at-least-16-chars-long@db:5432/multiagent",
    "JWT_SECRET": "jwt-test-secret-at-least-16",
    "MASTER_ENCRYPTION_KEY": "ab" * 32,
    "SERVICE_TOKEN_SECRET": "service-token-at-least-16-ch",
    "SEED_ADMIN_EMAIL": "admin@example.com",
    "SEED_ADMIN_PASSWORD": "seed-admin-pass-at-least-16",
    "SIGNUP_MODE": "invite",
    "LLM_PROVIDER": "mock",
    "TOOL_TRANSPORT": "inprocess",
    "APP_ENV": "development",
    "APP_ORIGIN": "http://localhost:3000",
}


@pytest.fixture(autouse=True)
def _test_env(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Generator[None, None, None]:
    if "integration" in request.node.nodeid:
        monkeypatch.setenv("LLM_PROVIDER", "mock")
        yield
        return
    get_settings.cache_clear()
    for key, value in _VALID_ENV.items():
        monkeypatch.setenv(key, value)
    yield
    get_settings.cache_clear()
