"""Orchestration for MCP discover / ingest."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import Job
from multiagent_os.db.models import JobSource as JobSourceRow
from multiagent_os.discovery.manual import ManualJobSource
from multiagent_os.discovery.sync import ingest_manual_job, refresh_watchlist
from multiagent_os.discovery.watchlist import enqueue_watchlist_refresh


async def discover_jobs(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    watchlist_id: uuid.UUID | None,
    schedule_only: bool = False,
) -> dict[str, int]:
    if watchlist_id is not None:
        row = await session.scalar(
            select(JobSourceRow).where(
                JobSourceRow.workspace_id == workspace_id,
                JobSourceRow.id == watchlist_id,
            ),
        )
        if row is None:
            msg = "Watchlist not found"
            raise ValueError(msg)
        if schedule_only:
            await enqueue_watchlist_refresh(
                session, workspace_id=workspace_id, watchlist_id=watchlist_id
            )
            return {"scheduled": 1, "seen": 0, "closed": 0}
        seen, closed = await refresh_watchlist(
            session, workspace_id=workspace_id, watchlist_id=watchlist_id
        )
        return {"scheduled": 0, "seen": seen, "closed": closed}

    rows = (
        await session.scalars(
            select(JobSourceRow).where(
                JobSourceRow.workspace_id == workspace_id,
                JobSourceRow.enabled.is_(True),
                JobSourceRow.provider != "manual",
            ),
        )
    ).all()
    total_seen = 0
    total_closed = 0
    scheduled = 0
    for row in rows:
        if schedule_only:
            await enqueue_watchlist_refresh(session, workspace_id=workspace_id, watchlist_id=row.id)
            scheduled += 1
            continue
        seen, closed = await refresh_watchlist(
            session, workspace_id=workspace_id, watchlist_id=row.id
        )
        total_seen += seen
        total_closed += closed
    return {
        "scheduled": scheduled,
        "seen": total_seen,
        "closed": total_closed,
    }


async def ingest_job_manual(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    title: str,
    description_text: str | None,
    apply_url: str | None,
    company_name: str | None,
    page_url: str | None,
) -> Job:
    source = ManualJobSource(
        title=title,
        description_text=description_text,
        apply_url=apply_url,
        company_name=company_name,
        page_url=page_url,
    )
    jobs = await source.list_jobs()
    if not jobs:
        raise ValueError("No job produced from manual input")
    job_id = await ingest_manual_job(
        session, workspace_id=workspace_id, job=jobs[0], watchlist_id=None
    )
    row = await session.scalar(
        select(Job).where(Job.workspace_id == workspace_id, Job.id == job_id)
    )
    if row is None:
        raise ValueError("Job row missing after ingest")
    return row
