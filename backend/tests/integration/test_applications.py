"""Integration tests for application Kanban API."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from tests.csrf_helpers import csrf_header_from_client

from multiagent_os.api.app import create_app
from multiagent_os.auth.csrf import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from multiagent_os.core.config import get_settings
from multiagent_os.db.models import Company, Job
from multiagent_os.db.session import reset_engine_cache

pytestmark = pytest.mark.integration

_ORIGIN = {"Origin": "http://localhost:3000"}


def _login(client: TestClient, email: str, password: str) -> None:
    get_settings.cache_clear()
    reset_engine_cache()
    client.cookies.set(CSRF_COOKIE_NAME, "bootstrap-csrf")
    response = client.post(
        "/auth/login",
        json={"email": email, "password": password},
        headers={CSRF_HEADER_NAME: "bootstrap-csrf", **_ORIGIN},
    )
    assert response.status_code == 200, response.text


@pytest.fixture
def client() -> TestClient:
    get_settings.cache_clear()
    reset_engine_cache()
    return TestClient(create_app())


async def _seed_job(admin_engine: AsyncEngine, workspace_id: uuid.UUID) -> uuid.UUID:
    job_id = uuid.uuid4()
    company_id = uuid.uuid4()
    async with AsyncSession(admin_engine) as session, session.begin():
        session.add(Company(id=company_id, workspace_id=workspace_id, name="Acme"))
        await session.flush()
        session.add(
            Job(
                id=job_id,
                workspace_id=workspace_id,
                company_id=company_id,
                company_name="Acme",
                title="Engineer",
            ),
        )
    return job_id


def test_application_pipeline_and_version_conflict(
    client: TestClient,
    isolation_fixtures,
    admin_engine: AsyncEngine,
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    _login(client, fixtures.tenant_a.email, fixtures.tenant_a.password)
    headers = {**csrf_header_from_client(client), **_ORIGIN}

    import asyncio

    job_id = asyncio.run(_seed_job(admin_engine, fixtures.tenant_a.workspace_id))

    create = client.post("/applications", json={"job_id": str(job_id)}, headers=headers)
    assert create.status_code == 200, create.text
    app = create.json()
    app_id = app["id"]
    assert app["status"] == "saved"
    assert app["version"] == 1

    move = client.post(
        f"/applications/{app_id}/move",
        json={"to_status": "preparing", "note": "drafting", "expected_version": 1},
        headers=headers,
    )
    assert move.status_code == 200, move.text
    assert move.json()["status"] == "preparing"
    assert move.json()["version"] == 2

    bad_move = client.post(
        f"/applications/{app_id}/move",
        json={"to_status": "applied", "expected_version": 1},
        headers=headers,
    )
    assert bad_move.status_code == 409

    to_ready = client.post(
        f"/applications/{app_id}/move",
        json={"to_status": "ready", "expected_version": 2},
        headers=headers,
    )
    assert to_ready.status_code == 200, to_ready.text

    applied = client.post(
        f"/applications/{app_id}/move",
        json={"to_status": "applied", "expected_version": 3},
        headers=headers,
    )
    assert applied.status_code == 200, applied.text

    timeline = client.get(f"/applications/{app_id}/timeline")
    assert timeline.status_code == 200
    events = timeline.json()
    assert len(events) >= 4
    assert events[-1]["to_status"] == "applied"
    assert events[-1]["actor_type"] == "user"

    due_at = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    overdue_at = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    patch = client.patch(
        f"/applications/{app_id}",
        json={
            "expected_version": 4,
            "next_action": "Follow up recruiter",
            "due_at": due_at,
            "contacts": [{"name": "Alex", "email": "alex@example.com"}],
            "follow_ups": [
                {"id": "fu-1", "action": "Send thank-you", "due_at": overdue_at},
            ],
        },
        headers=headers,
    )
    assert patch.status_code == 200, patch.text

    stats = client.get("/applications/stats")
    assert stats.status_code == 200
    body = stats.json()
    assert body["by_column"]["applied"] >= 1
    assert any(item["kind"] == "follow_up" for item in body["follow_ups_overdue"])

    column = client.get("/applications", params={"status": "applied"})
    assert column.status_code == 200
    assert any(row["id"] == app_id for row in column.json())

    note = client.post(
        f"/applications/{app_id}/notes",
        json={"text": "Spoke with recruiter", "expected_version": patch.json()["version"]},
        headers=headers,
    )
    assert note.status_code == 200
    assert note.json()["user_notes"]
