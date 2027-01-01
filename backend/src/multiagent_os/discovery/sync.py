"""Upsert discovered jobs for a workspace watchlist."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import Job
from multiagent_os.db.models import JobSource as JobSourceRow
from multiagent_os.discovery.factory import job_source_client
from multiagent_os.discovery.filters import apply_watchlist_filters
from multiagent_os.discovery.types import NormalizedJob


def payload_hash(job: NormalizedJob) -> str:
    canonical = json.dumps(job.raw_payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def refresh_watchlist(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    watchlist_id: uuid.UUID,
) -> tuple[int, int]:
    """Return (seen_count, closed_count)."""
    row = await session.scalar(
        select(JobSourceRow).where(
            JobSourceRow.workspace_id == workspace_id,
            JobSourceRow.id == watchlist_id,
            JobSourceRow.enabled.is_(True),
        ),
    )
    if row is None:
        msg = "Watchlist not found"
        raise ValueError(msg)
    if row.provider == "manual":
        return 0, 0

    client = job_source_client(row)
    listed = await client.list_jobs()
    filtered = apply_watchlist_filters(
        listed,
        keywords=list(row.keywords or []),
        remote_only=row.remote_only,
        region_filter=row.region_filter,
    )
    now = datetime.now(UTC)
    seen_external: set[str] = set()
    for item in filtered:
        seen_external.add(item.external_id)
        await _upsert_job(
            session, workspace_id=workspace_id, watchlist_id=watchlist_id, job=item, now=now
        )
    closed = await _close_missing(
        session,
        workspace_id=workspace_id,
        watchlist_id=watchlist_id,
        seen_external=seen_external,
        now=now,
    )
    row.last_refresh_at = now
    return len(filtered), closed


async def ingest_manual_job(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    job: NormalizedJob,
    watchlist_id: uuid.UUID | None = None,
) -> uuid.UUID:
    now = datetime.now(UTC)
    job_id = await _upsert_job(
        session,
        workspace_id=workspace_id,
        watchlist_id=watchlist_id,
        job=job,
        now=now,
    )
    return job_id


async def _upsert_job(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    watchlist_id: uuid.UUID | None,
    job: NormalizedJob,
    now: datetime,
) -> uuid.UUID:
    phash = payload_hash(job)
    query = select(Job).where(
        Job.workspace_id == workspace_id,
        Job.external_id == job.external_id,
    )
    if watchlist_id is None:
        query = query.where(Job.job_source_id.is_(None))
    else:
        query = query.where(Job.job_source_id == watchlist_id)
    existing = await session.scalar(query)
    apply_str = str(job.apply_url)
    if existing is None:
        entity = Job(
            workspace_id=workspace_id,
            job_source_id=watchlist_id,
            external_id=job.external_id,
            title=job.title,
            company_id=None,
            company_name=job.company_name or "",
            location=job.location,
            apply_url=apply_str,
            description_text=job.description_text,
            is_remote=job.is_remote,
            salary_min=job.salary_min,
            salary_max=job.salary_max,
            salary_currency=job.salary_currency,
            raw_payload_hash=phash,
            first_seen_at=now,
            last_seen_at=now,
            closed_at=None,
        )
        session.add(entity)
        await session.flush()
        return entity.id

    existing.title = job.title
    existing.company_name = job.company_name or existing.company_name
    existing.location = job.location
    existing.apply_url = apply_str
    existing.description_text = job.description_text
    existing.is_remote = job.is_remote
    existing.salary_min = job.salary_min
    existing.salary_max = job.salary_max
    existing.salary_currency = job.salary_currency
    existing.raw_payload_hash = phash
    existing.last_seen_at = now
    existing.closed_at = None
    return existing.id


async def _close_missing(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    watchlist_id: uuid.UUID,
    seen_external: set[str],
    now: datetime,
) -> int:
    rows = (
        await session.scalars(
            select(Job).where(
                Job.workspace_id == workspace_id,
                Job.job_source_id == watchlist_id,
                Job.closed_at.is_(None),
            ),
        )
    ).all()
    closed = 0
    for row in rows:
        if row.external_id and row.external_id not in seen_external:
            row.closed_at = now
            closed += 1
    return closed
