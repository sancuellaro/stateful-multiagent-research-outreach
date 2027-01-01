"""Watchlist API and discovery agent integration tests."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from multiagent_os.api.app import app
from multiagent_os.auth.csrf import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from multiagent_os.auth.throttle import clear_throttle_state
from multiagent_os.core.config import get_settings
from multiagent_os.db.session import reset_engine_cache

pytestmark = pytest.mark.integration

_ORIGIN = {"Origin": "http://localhost:3000"}
_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "discovery"


def _csrf_headers(client: TestClient) -> dict[str, str]:
    values = [c.value for c in client.cookies.jar if c.name == CSRF_COOKIE_NAME]
    assert values
    return {CSRF_HEADER_NAME: values[-1], **_ORIGIN}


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


def _register(client: TestClient) -> None:
    client.cookies.set(CSRF_COOKIE_NAME, "bootstrap-csrf")
    email = f"watch-{uuid.uuid4().hex[:8]}@example.com"
    reg = client.post(
        "/auth/register",
        json={"email": email, "password": "Correct-Horse-123"},
        headers={CSRF_HEADER_NAME: "bootstrap-csrf", **_ORIGIN},
    )
    assert reg.status_code == 200, reg.text


def test_watchlist_create_list_and_sync(
    client: TestClient,
    open_signup: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = json.loads((_FIXTURES / "greenhouse_stripe_sample.json").read_text(encoding="utf-8"))

    async def _fake_fetch(url: str) -> object:
        _ = url
        return fixture

    monkeypatch.setattr("multiagent_os.discovery.greenhouse.fetch_board_json", _fake_fetch)
    _register(client)

    created = client.post(
        "/watchlists",
        json={
            "name": "Stripe GH",
            "provider": "greenhouse",
            "board_token": "stripe",
            "keywords": ["sales"],
        },
        headers=_csrf_headers(client),
    )
    assert created.status_code == 200, created.text
    watchlist_id = created.json()["id"]

    listed = client.get("/watchlists")
    assert listed.status_code == 200
    assert any(row["id"] == watchlist_id for row in listed.json())

    synced = client.post(f"/watchlists/{watchlist_id}/sync", headers=_csrf_headers(client))
    assert synced.status_code == 200, synced.text
    body = synced.json()
    assert body["seen"] == 2
    assert body["ranked"] >= 1

    opps = client.get("/opportunities")
    assert opps.status_code == 200
    assert len(opps.json()) >= 1
    assert any(row["effective_score"] is not None for row in opps.json())


def test_watchlist_rejects_linkedin_provider(
    client: TestClient,
    open_signup: None,
) -> None:
    _register(client)
    denied = client.post(
        "/watchlists",
        json={"name": "LI", "provider": "linkedin", "board_token": "jobs"},
        headers=_csrf_headers(client),
    )
    assert denied.status_code == 422


def test_discovery_run_ranks_existing_watchlist(
    client: TestClient,
    open_signup: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = json.loads((_FIXTURES / "greenhouse_stripe_sample.json").read_text(encoding="utf-8"))

    async def _fake_fetch(url: str) -> object:
        _ = url
        return fixture

    monkeypatch.setattr("multiagent_os.discovery.greenhouse.fetch_board_json", _fake_fetch)
    _register(client)
    created = client.post(
        "/watchlists",
        json={
            "name": "Stripe GH",
            "provider": "greenhouse",
            "board_token": "stripe",
            "keywords": ["sales"],
        },
        headers=_csrf_headers(client),
    )
    assert created.status_code == 200, created.text

    run = client.post(
        "/discovery/run",
        json={"keywords": ["sales"], "use_search": False},
        headers=_csrf_headers(client),
    )
    assert run.status_code == 200, run.text
    payload = run.json()
    assert payload["jobs_seen"] == 2
    assert payload["ranked"] >= 1
    assert payload["search_used"] is False
    assert any(step["name"] == "rank" for step in payload["steps"])
    assert payload["top_opportunities"]
