"""Citation validation for knowledge-backed paragraphs."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import KnowledgeChunk
from multiagent_os.knowledge.study_brief_schemas import StudyBriefContent


class InvalidChunkCitationError(ValueError):
    """Raised when a my_knowledge paragraph cites missing or foreign chunk ids."""


async def load_valid_chunk_ids(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    chunk_ids: list[uuid.UUID],
) -> set[uuid.UUID]:
    if not chunk_ids:
        return set()
    rows = await session.scalars(
        select(KnowledgeChunk.id).where(
            KnowledgeChunk.workspace_id == workspace_id,
            KnowledgeChunk.id.in_(chunk_ids),
        )
    )
    return set(rows.all())


async def validate_study_brief_citations(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    content: StudyBriefContent,
) -> None:
    """Ensure every my_knowledge paragraph cites only chunks in this workspace."""
    all_ids: list[uuid.UUID] = []
    for paragraph in content.all_paragraphs():
        if paragraph.source == "my_knowledge":
            if not paragraph.chunk_ids:
                msg = "my_knowledge paragraphs require at least one chunk_id"
                raise InvalidChunkCitationError(msg)
            all_ids.extend(paragraph.chunk_ids)
        elif paragraph.chunk_ids:
            msg = "model_general paragraphs must not cite chunk_ids"
            raise InvalidChunkCitationError(msg)

    if not all_ids:
        return
    valid = await load_valid_chunk_ids(session, workspace_id=workspace_id, chunk_ids=all_ids)
    missing = {cid for cid in all_ids if cid not in valid}
    if missing:
        msg = f"Unknown or inaccessible chunk_ids: {sorted(str(m) for m in missing)}"
        raise InvalidChunkCitationError(msg)
