"""Persist mock-interview weak spots as knowledge docs (not evidence)."""

from __future__ import annotations

import json
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import KnowledgeDoc
from multiagent_os.knowledge.source_types import WEAK_SPOT_SOURCE_TYPE


async def save_weak_spot_documents(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    opportunity_title: str,
    weak_spots: list[str],
    session_id: uuid.UUID | None = None,
) -> list[KnowledgeDoc]:
    rows: list[KnowledgeDoc] = []
    for spot in weak_spots:
        text = spot.strip()
        if not text:
            continue
        body = json.dumps(
            {
                "kind": "weak_spot",
                "topic": text,
                "opportunity_title": opportunity_title,
                "session_id": str(session_id) if session_id else None,
            },
            ensure_ascii=False,
            indent=2,
        )
        row = KnowledgeDoc(
            workspace_id=workspace_id,
            title=f"Weak spot: {text[:120]}",
            body_text=body,
            source_type=WEAK_SPOT_SOURCE_TYPE,
            source_format="json",
            ingestion_status="skipped",
            source_ref_id=session_id,
        )
        session.add(row)
        rows.append(row)
    if rows:
        await session.flush()
    return rows
