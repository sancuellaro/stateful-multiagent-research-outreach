"""Watchlist scheduling via task_queue."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import JobSource as JobSourceRow
from multiagent_os.db.models import TaskQueue

JOB_WATCHLIST_REFRESH_TASK = "job_watchlist_refresh"


async def enqueue_watchlist_refresh(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    watchlist_id: uuid.UUID,
) -> None:
    key = f"job_watchlist_refresh:{watchlist_id}"
    existing = await session.scalar(
        select(TaskQueue.id).where(
            TaskQueue.task_type == JOB_WATCHLIST_REFRESH_TASK,
            TaskQueue.idempotency_key == key,
            TaskQueue.status.in_(("pending", "processing")),
        ),
    )
    if existing is not None:
        return
    session.add(
        TaskQueue(
            workspace_id=workspace_id,
            task_type=JOB_WATCHLIST_REFRESH_TASK,
            resource_id=watchlist_id,
            idempotency_key=key,
        ),
    )


async def schedule_all_enabled_watchlists(session: AsyncSession, *, workspace_id: uuid.UUID) -> int:
    rows = (
        await session.scalars(
            select(JobSourceRow).where(
                JobSourceRow.workspace_id == workspace_id,
                JobSourceRow.enabled.is_(True),
                JobSourceRow.provider != "manual",
            ),
        )
    ).all()
    for row in rows:
        await enqueue_watchlist_refresh(
            session,
            workspace_id=workspace_id,
            watchlist_id=row.id,
        )
    return len(rows)
