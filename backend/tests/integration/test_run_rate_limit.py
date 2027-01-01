"""POST /runs workspace rate limit (Postgres buckets, tenant isolation)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from tests.csrf_helpers import csrf_header_from_client
from tests.factories import IsolationFixtures, TenantFixture

from multiagent_os.api.app import create_app
from multiagent_os.auth.csrf import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from multiagent_os.core.config import get_settings
from multiagent_os.db.models import AgentRun, RateLimitBucket
from multiagent_os.db.session import reset_engine_cache

pytestmark = pytest.mark.integration

_ORIGIN = {"Origin": "http://localhost:3000"}
_RUN_BODY = {
    "graph_name": "research_pipeline",
    "input": {
        "job_description_text": (
            "Northwind Example is hiring a backend engineer to build APIs and data pipelines."
        ),
        "company_name": "Northwind Example",
    },
}


def _login(client: TestClient, tenant: TenantFixture) -> None:
    get_settings.cache_clear()
    reset_engine_cache()
    client.cookies.set(CSRF_COOKIE_NAME, "bootstrap-csrf")
    response = client.post(
        "/auth/login",
        json={"email": tenant.email, "password": tenant.password},
        headers={CSRF_HEADER_NAME: "bootstrap-csrf", **_ORIGIN},
    )
    assert response.status_code == 200, response.text


def _client_for(tenant: TenantFixture) -> TestClient:
    client = TestClient(create_app())
    _login(client, tenant)
    return client


def _post_run(client: TestClient) -> object:
    return client.post("/runs", json=_RUN_BODY, headers=csrf_header_from_client(client))


@pytest.fixture(autouse=True)
async def _clear_run_buckets(
    isolation_fixtures: IsolationFixtures,
    admin_engine: AsyncEngine,
) -> None:
    workspace_ids = [
        isolation_fixtures.tenant_a.workspace_id,
        isolation_fixtures.tenant_b.workspace_id,
    ]
    async with AsyncSession(admin_engine) as session, session.begin():
        await session.execute(
            delete(RateLimitBucket).where(RateLimitBucket.workspace_id.in_(workspace_ids))
        )


@pytest.fixture
def tight_run_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUN_CREATE_RATE_LIMIT", "2")
    monkeypatch.setenv("RUN_CREATE_RATE_WINDOW_SECONDS", "60")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _run_count(admin_engine: AsyncEngine, workspace_id: object) -> int:
    async with AsyncSession(admin_engine) as session:
        count = await session.scalar(
            select(func.count()).select_from(AgentRun).where(AgentRun.workspace_id == workspace_id)
        )
    return int(count or 0)


@pytest.mark.asyncio
async def test_run_create_under_limit_succeeds(
    tight_run_limit: None,
    isolation_fixtures: IsolationFixtures,
) -> None:
    _ = tight_run_limit
    client = _client_for(isolation_fixtures.tenant_a)
    first = _post_run(client)
    second = _post_run(client)
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text


@pytest.mark.asyncio
async def test_run_create_over_limit_returns_429(
    tight_run_limit: None,
    isolation_fixtures: IsolationFixtures,
    admin_engine: AsyncEngine,
) -> None:
    _ = tight_run_limit
    tenant = isolation_fixtures.tenant_a
    client = _client_for(tenant)
    assert _post_run(client).status_code == 200
    assert _post_run(client).status_code == 200
    before = await _run_count(admin_engine, tenant.workspace_id)
    blocked = _post_run(client)
    assert blocked.status_code == 429, blocked.text
    assert blocked.headers.get("retry-after")
    assert int(blocked.headers["retry-after"]) >= 1
    body = blocked.json()
    assert body["error"]["code"] == "RATE_LIMITED"
    assert "limit for starting research runs" in body["error"]["message"]
    assert body["error"]["details"]["limit"] == 2
    after = await _run_count(admin_engine, tenant.workspace_id)
    assert after == before


@pytest.mark.asyncio
async def test_run_create_limit_is_isolated_per_workspace(
    tight_run_limit: None,
    isolation_fixtures: IsolationFixtures,
) -> None:
    _ = tight_run_limit
    client_a = _client_for(isolation_fixtures.tenant_a)
    client_b = _client_for(isolation_fixtures.tenant_b)
    assert _post_run(client_a).status_code == 200
    assert _post_run(client_a).status_code == 200
    assert _post_run(client_a).status_code == 429
    allowed_b = _post_run(client_b)
    assert allowed_b.status_code == 200, allowed_b.text


@pytest.mark.asyncio
async def test_run_create_limit_resets_after_window(
    tight_run_limit: None,
    isolation_fixtures: IsolationFixtures,
    admin_engine: AsyncEngine,
) -> None:
    _ = tight_run_limit
    tenant = isolation_fixtures.tenant_a
    client = _client_for(tenant)
    assert _post_run(client).status_code == 200
    assert _post_run(client).status_code == 200
    assert _post_run(client).status_code == 429

    expired = datetime.now(UTC) - timedelta(seconds=120)
    async with AsyncSession(admin_engine) as session, session.begin():
        await session.execute(
            update(RateLimitBucket)
            .where(
                RateLimitBucket.workspace_id == tenant.workspace_id,
                RateLimitBucket.bucket_key == "runs:create",
            )
            .values(window_start=expired)
        )

    reset = _post_run(client)
    assert reset.status_code == 200, reset.text
