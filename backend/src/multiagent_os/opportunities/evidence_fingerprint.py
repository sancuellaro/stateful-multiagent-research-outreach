"""Fingerprint verified evidence for stale score detection."""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import Evidence


async def verified_evidence_fingerprint(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> str:
    rows = (
        await session.execute(
            select(Evidence.id, Evidence.updated_at)
            .where(
                Evidence.workspace_id == workspace_id,
                Evidence.status == "verified",
            )
            .order_by(Evidence.id),
        )
    ).all()
    parts = [f"{row.id}:{row.updated_at.isoformat()}" for row in rows]
    payload = "|".join(parts)
    return hashlib.sha256(payload.encode()).hexdigest()
