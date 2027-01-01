"""Integration tests for job discovery sync and task queue."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import func, select

from multiagent_os.db.models import Job, JobSource, TaskQueue
from multiagent_os.db.session import tenant_session
from multiagent_os.discovery.service import discover_jobs, ingest_job_manual
from multiagent_os.discovery.watchlist import JOB_WATCHLIST_REFRESH_TASK, enqueue_watchlist_refresh
from multiagent_os.worker.task_queue import claim_next_task

pytestmark = pytest.mark.integration

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "discovery"


@pytest.fixture
def greenhouse_fixture() -> object:
    return json.loads((_FIXTURES / "greenhouse_stripe_sample.json").read_text(encoding="utf-8"))


async def test_discovery_sync_from_fixture(
    isolation_fixtures,
    greenhouse_fixture: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures

    async def _fake_fetch(url: str) -> object:
        return greenhouse_fixture

    monkeypatch.setattr(
        "multiagent_os.discovery.greenhouse.fetch_board_json",
        _fake_fetch,
    )

    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        watchlist = JobSource(
            workspace_id=fixtures.tenant_a.workspace_id,
            name="Stripe GH",
            provider="greenhouse",
            board_token="stripe",
            keywords=[],
            enabled=True,
        )
        session.add(watchlist)
        await session.flush()
        wid = watchlist.id

    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        stats = await discover_jobs(
            session, workspace_id=fixtures.tenant_a.workspace_id, watchlist_id=wid
        )
        assert stats["seen"] == 2

    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        count = await session.scalar(
            select(func.count()).select_from(Job).where(Job.job_source_id == wid)
        )
        assert count == 2


async def test_discovery_ingest_manual_text(isolation_fixtures) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        row = await ingest_job_manual(
            session,
            workspace_id=fixtures.tenant_a.workspace_id,
            title="Backend Engineer",
            description_text="Build APIs",
            apply_url="https://example.com/jobs/1",
            company_name="Example Co",
            page_url=None,
        )
        assert row.title == "Backend Engineer"
        assert row.is_remote is None
        assert row.salary_min is None


async def test_discovery_enqueue_watchlist_task(isolation_fixtures) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    source_id = uuid.uuid4()
    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        session.add(
            JobSource(
                id=source_id,
                workspace_id=fixtures.tenant_a.workspace_id,
                name="Lever demo",
                provider="lever",
                board_token="leverdemo",
            ),
        )
        await enqueue_watchlist_refresh(
            session,
            workspace_id=fixtures.tenant_a.workspace_id,
            watchlist_id=source_id,
        )

    from multiagent_os.db.session import plain_session

    async with plain_session() as session:
        claimed = await claim_next_task(session, task_type=JOB_WATCHLIST_REFRESH_TASK)
        while claimed is not None and claimed.resource_id != source_id:
            claimed = await claim_next_task(session, task_type=JOB_WATCHLIST_REFRESH_TASK)
    assert claimed is not None
    assert claimed.resource_id == source_id
    async with plain_session() as session:
        pending = await session.scalar(select(func.count()).select_from(TaskQueue))
    assert pending is not None
