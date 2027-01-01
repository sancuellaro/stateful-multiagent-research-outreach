"""Vault API integration tests."""

from __future__ import annotations

import logging
import uuid

import pytest
from fastapi.testclient import TestClient

from multiagent_os.api.app import app
from multiagent_os.auth.csrf import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from multiagent_os.auth.throttle import clear_throttle_state
from multiagent_os.core.config import get_settings
from multiagent_os.db.session import reset_engine_cache

pytestmark = pytest.mark.integration

_ORIGIN = {"Origin": "http://localhost:3000"}
FAKE_KEY = "sk-FAKE_VAULT_KEY_DO_NOT_LEAK_4242"


def _csrf_token(client: TestClient) -> str:
    values = [c.value for c in client.cookies.jar if c.name == CSRF_COOKIE_NAME]
    assert values
    return values[-1]


def _csrf_headers(client: TestClient) -> dict[str, str]:
    return {CSRF_HEADER_NAME: _csrf_token(client), **_ORIGIN}


@pytest.fixture
def client() -> TestClient:
    get_settings.cache_clear()
    reset_engine_cache()
    clear_throttle_state()
    return TestClient(app)


@pytest.fixture
def open_signup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIGNUP_MODE", "open")
    get_settings.cache_clear()


def _register_and_auth(client: TestClient, password: str) -> None:
    client.cookies.set(CSRF_COOKIE_NAME, "bootstrap-csrf")
    email = f"vault-{uuid.uuid4().hex[:8]}@example.com"
    reg = client.post(
        "/auth/register",
        json={"email": email, "password": password},
        headers={CSRF_HEADER_NAME: "bootstrap-csrf", **_ORIGIN},
    )
    assert reg.status_code == 200, reg.text


def test_vault_add_list_delete_never_echoes_secret(
    client: TestClient,
    open_signup: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    _register_and_auth(client, "Correct-Horse-123")
    add = client.post(
        "/vault/secrets",
        json={"provider": "mock", "api_key": FAKE_KEY},
        headers=_csrf_headers(client),
    )
    assert add.status_code == 200, add.text
    body = add.json()
    assert body["provider"] == "mock"
    assert body["last4"] == FAKE_KEY[-4:]
    assert FAKE_KEY not in add.text

    listed = client.get("/vault/secrets")
    assert listed.status_code == 200
    assert FAKE_KEY not in listed.text
    assert listed.json()["secrets"][0]["last4"] == FAKE_KEY[-4:]

    tested = client.post("/vault/secrets/mock/test", headers=_csrf_headers(client))
    assert tested.status_code == 200
    assert FAKE_KEY not in tested.text

    deleted = client.delete("/vault/secrets/mock", headers=_csrf_headers(client))
    assert deleted.status_code == 204
    assert FAKE_KEY not in caplog.text
    assert "DO_NOT_LEAK" not in caplog.text
