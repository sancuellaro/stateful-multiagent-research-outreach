"""Workspace evidence and knowledge lists stay tenant-scoped."""

from __future__ import annotations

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


@pytest.fixture
def client() -> TestClient:
    get_settings.cache_clear()
    reset_engine_cache()
    clear_throttle_state()
    return TestClient(app)


def _register(client: TestClient) -> None:
    client.cookies.set(CSRF_COOKIE_NAME, "bootstrap-csrf")
    email = f"list-{uuid.uuid4().hex[:8]}@example.com"
    response = client.post(
        "/auth/register",
        json={"email": email, "password": "Correct-Horse-123"},
        headers={CSRF_HEADER_NAME: "bootstrap-csrf", **_ORIGIN},
    )
    assert response.status_code == 200, response.text


def test_empty_workspace_lists_are_empty(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SIGNUP_MODE", "open")
    get_settings.cache_clear()
    _register(client)
    evidences = client.get("/evidences")
    docs = client.get("/knowledge/docs")
    assert evidences.status_code == 200
    assert docs.status_code == 200
    assert evidences.json() == []
    assert docs.json() == []
