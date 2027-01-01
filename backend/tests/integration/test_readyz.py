"""Readiness probe integration tests."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from multiagent_os.api.app import create_app
from multiagent_os.core.config import get_settings
from multiagent_os.db.session import reset_engine_cache

pytestmark = pytest.mark.integration


@pytest.fixture
def client() -> TestClient:
    get_settings.cache_clear()
    reset_engine_cache()
    return TestClient(create_app())


async def _touch_worker(admin_engine: AsyncEngine) -> None:
    async with AsyncSession(admin_engine) as session, session.begin():
        await session.execute(
            text(
                """
                INSERT INTO worker_heartbeats (worker_name, last_seen_at)
                VALUES ('default', :seen_at)
                ON CONFLICT (worker_name)
                DO UPDATE SET last_seen_at = EXCLUDED.last_seen_at
                """
            ),
            {"seen_at": datetime.now(UTC)},
        )


def test_readyz_reports_checks(client: TestClient, admin_engine: AsyncEngine) -> None:
    import asyncio

    asyncio.run(_touch_worker(admin_engine))
    response = client.get("/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    checks = body["checks"]
    assert checks["database"] is True
    assert checks["alembic_at_head"] is True
    assert checks["vector_extension"] is True
    assert checks["worker_heartbeat"] is True
