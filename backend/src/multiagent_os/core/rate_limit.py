"""Per-workspace fixed-window rate limits stored in ``rate_limit_buckets``."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import RateLimitBucket

RUN_CREATE_BUCKET = "runs:create"


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int
    window_seconds: int


async def consume_workspace_rate_limit(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    bucket_key: str,
    limit: int,
    window_seconds: int,
    now: datetime | None = None,
) -> RateLimitDecision:
    """Count one attempt for this workspace and bucket.

    ``workspace_id`` must come from the authenticated request context. The row
    lock keeps two API processes from both passing the same last slot.
    A rejected attempt does not increase ``count``.
    """
    if limit < 1 or window_seconds < 1:
        msg = "rate limit and window must be positive"
        raise ValueError(msg)
    moment = now or datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)

    await session.execute(
        text(
            """
            INSERT INTO rate_limit_buckets (
                id, workspace_id, bucket_key, window_start, count, created_at, updated_at
            )
            VALUES (
                :id, :workspace_id, :bucket_key, :window_start, 0, :window_start, :window_start
            )
            ON CONFLICT (workspace_id, bucket_key) DO NOTHING
            """
        ),
        {
            "id": uuid.uuid4(),
            "workspace_id": workspace_id,
            "bucket_key": bucket_key,
            "window_start": moment,
        },
    )
    row = await session.scalar(
        select(RateLimitBucket)
        .where(
            RateLimitBucket.workspace_id == workspace_id,
            RateLimitBucket.bucket_key == bucket_key,
        )
        .with_for_update()
    )
    if row is None:
        msg = "rate limit bucket was not visible for this workspace"
        raise RuntimeError(msg)

    window_start = row.window_start
    if window_start.tzinfo is None:
        window_start = window_start.replace(tzinfo=UTC)
    elapsed = moment - window_start
    if elapsed >= timedelta(seconds=window_seconds):
        row.window_start = moment
        row.count = 0
        window_start = moment
        elapsed = timedelta(0)

    retry_after = max(1, window_seconds - int(elapsed.total_seconds()))
    if row.count >= limit:
        return RateLimitDecision(
            allowed=False,
            limit=limit,
            remaining=0,
            retry_after_seconds=retry_after,
            window_seconds=window_seconds,
        )

    row.count += 1
    row.updated_at = moment
    return RateLimitDecision(
        allowed=True,
        limit=limit,
        remaining=max(0, limit - row.count),
        retry_after_seconds=retry_after,
        window_seconds=window_seconds,
    )
