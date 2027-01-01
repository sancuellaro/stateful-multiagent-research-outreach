"""Shared task_queue claim / finish helpers (worker, no tenant RLS)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import TaskQueue

_MAX_ATTEMPTS_DEFAULT = 5


@dataclass(frozen=True)
class ClaimedTask:
    task_id: uuid.UUID
    workspace_id: uuid.UUID
    task_type: str
    resource_id: uuid.UUID | None
    attempts: int


def _backoff_seconds(attempts: int) -> int:
    return min(300, 2**attempts)


async def claim_next_task(
    session: AsyncSession,
    *,
    task_type: str | None = None,
) -> ClaimedTask | None:
    now = datetime.now(UTC)
    filters = [
        TaskQueue.status == "pending",
        or_(TaskQueue.next_run_at.is_(None), TaskQueue.next_run_at <= now),
    ]
    if task_type is not None:
        filters.append(TaskQueue.task_type == task_type)

    row = await session.scalar(
        select(TaskQueue)
        .where(*filters)
        .order_by(TaskQueue.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if row is None:
        return None
    await session.execute(
        update(TaskQueue)
        .where(TaskQueue.id == row.id)
        .values(status="processing", attempts=row.attempts + 1)
    )
    return ClaimedTask(
        task_id=row.id,
        workspace_id=row.workspace_id,
        task_type=row.task_type,
        resource_id=row.resource_id,
        attempts=row.attempts + 1,
    )


async def complete_task(session: AsyncSession, task_id: uuid.UUID) -> None:
    await session.execute(
        update(TaskQueue)
        .where(TaskQueue.id == task_id)
        .values(status="completed", last_error=None, next_run_at=None)
    )


async def fail_task(
    session: AsyncSession,
    task_id: uuid.UUID,
    *,
    attempts: int,
    error: str,
    max_attempts: int = _MAX_ATTEMPTS_DEFAULT,
) -> None:
    if attempts >= max_attempts:
        await session.execute(
            update(TaskQueue)
            .where(TaskQueue.id == task_id)
            .values(status="dead", last_error=error[:512], next_run_at=None)
        )
        return
    delay = _backoff_seconds(attempts)
    await session.execute(
        update(TaskQueue)
        .where(TaskQueue.id == task_id)
        .values(
            status="pending",
            last_error=error[:512],
            next_run_at=datetime.now(UTC) + timedelta(seconds=delay),
        )
    )
