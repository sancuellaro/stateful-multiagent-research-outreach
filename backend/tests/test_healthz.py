"""HTTP health endpoint tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from multiagent_os.api.app import app


def test_healthz_returns_ok() -> None:
    client = TestClient(app)
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
