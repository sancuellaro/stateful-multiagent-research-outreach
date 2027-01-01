"""Dedup linking rules (in-memory jobs)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from multiagent_os.db.models import Job
from multiagent_os.opportunities.dedup import deduplicate_workspace_jobs


def _make_job(
    *,
    workspace_id: uuid.UUID,
    apply_url: str | None = None,
    external_id: str | None = None,
    source_id: uuid.UUID | None = None,
    company: str = "Acme",
    title: str = "Engineer",
) -> Job:
    return Job(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        job_source_id=source_id,
        external_id=external_id,
        company_name=company,
        title=title,
        apply_url=apply_url,
        first_seen_at=datetime.now(UTC),
    )


@pytest.mark.asyncio
async def test_opportunity_dedup_table_url_and_external_id() -> None:
    workspace_id = uuid.uuid4()
    source_id = uuid.uuid4()
    j1 = _make_job(
        workspace_id=workspace_id,
        apply_url="https://example.com/jobs/1?utm_source=x",
        external_id="ext-1",
        source_id=source_id,
    )
    j2 = _make_job(
        workspace_id=workspace_id,
        apply_url="https://example.com/jobs/1?ref=y",
        external_id="ext-1",
        source_id=source_id,
    )
    session = AsyncMock()

    async def _scalar(stmt):
        _ = stmt
        return None

    async def _scalars(stmt):
        _ = stmt
        text = str(stmt)
        if "job_sources" in text:
            return MagicMock(all=MagicMock(return_value=[]))
        return MagicMock(all=MagicMock(return_value=[j1, j2]))

    session.scalars = _scalars

    linked = await deduplicate_workspace_jobs(session, workspace_id=workspace_id)
    assert linked >= 1
    assert j1.duplicate_of_job_id is None or j2.duplicate_of_job_id is None
    assert j1.duplicate_of_job_id is not None or j2.duplicate_of_job_id is not None
