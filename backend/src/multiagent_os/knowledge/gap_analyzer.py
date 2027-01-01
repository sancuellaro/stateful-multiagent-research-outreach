"""Map required skills/topics to covered | partial | missing using retrieval."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.knowledge.search import Hit, SearchContext, SearchFilters, hybrid_search
from multiagent_os.knowledge.study_brief_schemas import GapItemResult


def _token_overlap(query: str, snippet: str) -> int:
    tokens = {t for t in query.lower().split() if len(t) > 2}
    if not tokens:
        return 0
    hay = snippet.lower()
    return sum(1 for token in tokens if token in hay)


def _classify_topic(query: str, hits: list[Hit]) -> tuple[str, list[uuid.UUID], list[uuid.UUID]]:
    if not hits:
        return "missing", [], []

    chunk_ids: list[uuid.UUID] = []
    evidence_ids: list[uuid.UUID] = []
    for hit in hits[:5]:
        chunk_ids.append(hit.chunk_id)
        if hit.evidence_id is not None:
            evidence_ids.append(hit.evidence_id)

    top = hits[0]
    overlap = _token_overlap(query, top.snippet)
    if top.fts_rank == 1 or overlap >= 2:
        return "covered", chunk_ids, evidence_ids
    if overlap >= 1 or len(hits) >= 2:
        return "partial", chunk_ids, evidence_ids
    return "partial", chunk_ids, evidence_ids


async def analyze_knowledge_gaps(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    topics: list[str],
    user_id: uuid.UUID | None = None,
    k: int = 5,
) -> list[GapItemResult]:
    ctx = SearchContext(session=session, workspace_id=workspace_id, user_id=user_id)
    outcomes: list[GapItemResult] = []
    for raw in topics:
        topic = raw.strip()
        if not topic:
            continue
        hits = await hybrid_search(ctx, topic, k, SearchFilters())
        status, chunk_ids, evidence_ids = _classify_topic(topic, hits)
        outcomes.append(
            GapItemResult(
                topic=topic,
                status=status,
                chunk_ids=chunk_ids,
                evidence_ids=evidence_ids,
            )
        )
    return outcomes
