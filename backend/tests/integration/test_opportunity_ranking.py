"""Opportunity listing persists deterministic ranking scores."""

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


def _csrf_headers(client: TestClient) -> dict[str, str]:
    values = [c.value for c in client.cookies.jar if c.name == CSRF_COOKIE_NAME]
    assert values
    return {CSRF_HEADER_NAME: values[-1], **_ORIGIN}


def test_opportunity_list_writes_ranking_scores(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SIGNUP_MODE", "open")
    get_settings.cache_clear()
    client.cookies.set(CSRF_COOKIE_NAME, "bootstrap-csrf")
    email = f"rank-{uuid.uuid4().hex[:8]}@example.com"
    reg = client.post(
        "/auth/register",
        json={"email": email, "password": "Correct-Horse-123"},
        headers={CSRF_HEADER_NAME: "bootstrap-csrf", **_ORIGIN},
    )
    assert reg.status_code == 200, reg.text
    created = client.post(
        "/opportunities/paste",
        json={
            "title": "Backend Engineer",
            "company_name": "Nimbus Analytics",
            "description_text": (
                "Build Python APIs and reporting pipelines for a fictional analytics team."
            ),
        },
        headers=_csrf_headers(client),
    )
    assert created.status_code == 200, created.text
    listed = client.get("/opportunities")
    assert listed.status_code == 200, listed.text
    rows = listed.json()
    assert rows
    assert rows[0]["prefilter_score"] is not None
    assert rows[0]["attention_rank"] is not None
