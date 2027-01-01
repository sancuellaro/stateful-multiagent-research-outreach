"""Usage metering, quota reservation, and usage_events persistence."""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import UsageEvent, Workspace
from multiagent_os.llm.keys import KeySource


class QuotaExceededError(Exception):
    pass


async def reserve_platform_credits(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    amount_usd: Decimal,
) -> None:
    if amount_usd <= Decimal("0"):
        return
    result = await session.execute(
        update(Workspace)
        .where(Workspace.id == workspace_id)
        .where(Workspace.managed_credits_enabled.is_(True))
        .where(
            Workspace.managed_credits_balance_usd
            >= Workspace.managed_credits_reserved_usd + amount_usd
        )
        .values(managed_credits_reserved_usd=Workspace.managed_credits_reserved_usd + amount_usd)
    )
    if getattr(result, "rowcount", 0) != 1:
        raise QuotaExceededError("managed credit quota exceeded")


async def settle_platform_credits(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    reserved_usd: Decimal,
    actual_usd: Decimal,
) -> None:
    if reserved_usd <= Decimal("0") and actual_usd <= Decimal("0"):
        return
    await session.execute(
        update(Workspace)
        .where(Workspace.id == workspace_id)
        .values(
            managed_credits_reserved_usd=Workspace.managed_credits_reserved_usd - reserved_usd,
            managed_credits_balance_usd=Workspace.managed_credits_balance_usd - actual_usd,
        )
    )


async def record_usage_event(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID | None,
    run_id: uuid.UUID | None,
    node: str | None,
    model: str,
    input_tokens: int,
    output_tokens: int,
    latency_ms: int | None,
    cost_usd: Decimal,
    key_source: KeySource,
) -> UsageEvent:
    row = UsageEvent(
        workspace_id=workspace_id,
        user_id=user_id,
        run_id=run_id,
        node=node,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        latency_ms=latency_ms,
        cost_usd=cost_usd,
        key_source=key_source,
    )
    session.add(row)
    await session.flush()
    return row


async def load_run_usage_totals(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> tuple[int, int, Decimal]:
    """Return (call count, token total, cost) already stored for this run."""
    row = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(UsageEvent.input_tokens + UsageEvent.output_tokens), 0),
                func.coalesce(func.sum(UsageEvent.cost_usd), 0),
            ).where(
                UsageEvent.workspace_id == workspace_id,
                UsageEvent.run_id == run_id,
            )
        )
    ).one()
    return int(row[0] or 0), int(row[1] or 0), Decimal(row[2] or 0)


async def assert_workspace_exists(session: AsyncSession, workspace_id: uuid.UUID) -> Workspace:
    row = await session.get(Workspace, workspace_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return row


async def lock_workspace(session: AsyncSession, workspace_id: uuid.UUID) -> Workspace:
    row = await session.scalar(
        select(Workspace).where(Workspace.id == workspace_id).with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return row
