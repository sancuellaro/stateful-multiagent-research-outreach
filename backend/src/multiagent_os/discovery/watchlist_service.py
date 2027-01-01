"""Tenant-scoped watchlist CRUD for public job boards."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import JobSource as JobSourceRow

_ALLOWED_PROVIDERS = frozenset({"greenhouse", "lever", "ashby"})
_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")


def normalize_provider(provider: str) -> str:
    value = provider.strip().lower()
    if value not in _ALLOWED_PROVIDERS:
        msg = "Provider must be greenhouse, lever, or ashby"
        raise ValueError(msg)
    return value


def normalize_token(token: str) -> str:
    value = token.strip()
    if not _TOKEN_RE.fullmatch(value):
        msg = "Board token must be a short public board slug"
        raise ValueError(msg)
    return value


async def list_watchlists(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> list[JobSourceRow]:
    rows = (
        await session.scalars(
            select(JobSourceRow)
            .where(
                JobSourceRow.workspace_id == workspace_id,
                JobSourceRow.provider != "manual",
            )
            .order_by(JobSourceRow.created_at.desc()),
        )
    ).all()
    return list(rows)


async def get_watchlist(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    watchlist_id: uuid.UUID,
) -> JobSourceRow | None:
    return await session.scalar(
        select(JobSourceRow).where(
            JobSourceRow.workspace_id == workspace_id,
            JobSourceRow.id == watchlist_id,
        ),
    )


async def create_watchlist(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    name: str,
    provider: str,
    board_token: str,
    keywords: list[str] | None = None,
    remote_only: bool = False,
    region_filter: str | None = None,
    lever_region: str = "us",
) -> JobSourceRow:
    provider_n = normalize_provider(provider)
    token = normalize_token(board_token)
    existing = await session.scalar(
        select(JobSourceRow).where(
            JobSourceRow.workspace_id == workspace_id,
            JobSourceRow.provider == provider_n,
            JobSourceRow.board_token == token,
        ),
    )
    if existing is not None:
        existing.name = name.strip() or existing.name
        existing.keywords = [k.strip() for k in (keywords or []) if k.strip()] or None
        existing.remote_only = remote_only
        existing.region_filter = (region_filter or "").strip() or None
        existing.lever_region = "eu" if lever_region.strip().lower() == "eu" else "us"
        existing.enabled = True
        return existing
    row = JobSourceRow(
        workspace_id=workspace_id,
        name=name.strip() or f"{provider_n}:{token}",
        provider=provider_n,
        board_token=token,
        keywords=[k.strip() for k in (keywords or []) if k.strip()] or None,
        remote_only=remote_only,
        region_filter=(region_filter or "").strip() or None,
        lever_region="eu" if lever_region.strip().lower() == "eu" else "us",
        enabled=True,
    )
    session.add(row)
    await session.flush()
    return row


async def delete_watchlist(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    watchlist_id: uuid.UUID,
) -> bool:
    row = await get_watchlist(session, workspace_id=workspace_id, watchlist_id=watchlist_id)
    if row is None:
        return False
    await session.delete(row)
    return True
