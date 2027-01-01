"""Per-workspace company research cache with TTL."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.core.config import get_settings
from multiagent_os.db.models import CompanyResearchCache
from multiagent_os.research.schemas import CompanyBrief


def cache_key(company_name: str, urls: list[str]) -> str:
    normalized = company_name.strip().lower()
    ordered = sorted({u.strip() for u in urls if u.strip()})
    payload = json.dumps({"company": normalized, "urls": ordered}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


async def get_cached_brief(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    key: str,
) -> CompanyBrief | None:
    now = datetime.now(UTC)
    row = await session.scalar(
        select(CompanyResearchCache).where(
            CompanyResearchCache.workspace_id == workspace_id,
            CompanyResearchCache.cache_key == key,
            CompanyResearchCache.expires_at > now,
        ),
    )
    if row is None:
        return None
    return CompanyBrief.model_validate(row.brief_json).model_copy(update={"cache_hit": True})


async def store_brief(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    key: str,
    company_name: str,
    urls: list[str],
    brief: CompanyBrief,
) -> None:
    cfg = get_settings()
    ttl = timedelta(seconds=cfg.company_research_cache_ttl_seconds)
    now = datetime.now(UTC)
    expires = now + ttl
    existing = await session.scalar(
        select(CompanyResearchCache).where(
            CompanyResearchCache.workspace_id == workspace_id,
            CompanyResearchCache.cache_key == key,
        ),
    )
    payload = brief.model_copy(update={"cache_hit": False}).model_dump(mode="json")
    if existing is not None:
        existing.company_name = company_name
        existing.urls_json = urls
        existing.brief_json = payload
        existing.fetched_at = now
        existing.expires_at = expires
        return
    session.add(
        CompanyResearchCache(
            workspace_id=workspace_id,
            cache_key=key,
            company_name=company_name,
            urls_json=urls,
            brief_json=payload,
            fetched_at=now,
            expires_at=expires,
        ),
    )


async def purge_expired(session: AsyncSession, *, workspace_id: uuid.UUID) -> None:
    now = datetime.now(UTC)
    await session.execute(
        delete(CompanyResearchCache).where(
            CompanyResearchCache.workspace_id == workspace_id,
            CompanyResearchCache.expires_at <= now,
        ),
    )
