"""Hybrid lexical + vector knowledge search (Postgres FTS + pgvector).

Lexical ranking uses ``ts_rank_cd`` with ``websearch_to_tsquery`` — standard Postgres
full-text search, not true BM25.
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.llm.context import LlmCallContext
from multiagent_os.llm.router import get_embeddings

RRF_K = 60
_CANDIDATE_MULTIPLIER = 5


@dataclass(frozen=True)
class SearchFilters:
    doc_id: uuid.UUID | None = None
    source_type: str | None = None


@dataclass(frozen=True)
class SearchContext:
    session: AsyncSession
    workspace_id: uuid.UUID
    user_id: uuid.UUID | None = None


@dataclass(frozen=True)
class Hit:
    chunk_id: uuid.UUID
    doc_id: uuid.UUID
    evidence_id: uuid.UUID | None
    snippet: str
    fts_rank: int | None
    vector_rank: int | None
    rrf_score: float


class SearchMode(StrEnum):
    HYBRID = "hybrid"
    FTS = "fts"
    VECTOR = "vector"


def _snippet(content: str, *, max_len: int = 240) -> str:
    text = " ".join(content.split())
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def _vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{v:.8f}" for v in values) + "]"


_HYBRID_SQL = text(
    """
WITH
q AS (
  SELECT
    websearch_to_tsquery('english', :query) AS q_en,
    websearch_to_tsquery('spanish', :query) AS q_es
),
fts AS (
  SELECT
    c.id AS chunk_id,
    c.knowledge_doc_id AS doc_id,
    c.content,
  ROW_NUMBER() OVER (
      ORDER BY GREATEST(
        ts_rank_cd(c.tsv, q.q_en),
        ts_rank_cd(c.tsv, q.q_es)
      ) DESC
    ) AS fts_rank
  FROM knowledge_chunks c
  CROSS JOIN q
  INNER JOIN knowledge_docs d
    ON d.workspace_id = c.workspace_id AND d.id = c.knowledge_doc_id
  WHERE c.workspace_id = :workspace_id
    AND d.source_type <> 'study_brief'
    AND (c.tsv @@ q.q_en OR c.tsv @@ q.q_es)
    AND (NOT :apply_doc_id OR c.knowledge_doc_id = :doc_id)
    AND (NOT :apply_source_type OR d.source_type = :source_type)
  ORDER BY fts_rank
  LIMIT :candidate_limit
),
vec AS (
  SELECT
    c.id AS chunk_id,
    c.knowledge_doc_id AS doc_id,
    c.content,
  ROW_NUMBER() OVER (
      ORDER BY c.embedding <=> CAST(:query_embedding AS vector)
    ) AS vector_rank
  FROM knowledge_chunks c
  INNER JOIN knowledge_docs d
    ON d.workspace_id = c.workspace_id AND d.id = c.knowledge_doc_id
  WHERE c.workspace_id = :workspace_id
    AND d.source_type <> 'study_brief'
    AND c.embedding IS NOT NULL
    AND c.embedding_model = :embedding_model
    AND (NOT :apply_doc_id OR c.knowledge_doc_id = :doc_id)
    AND (NOT :apply_source_type OR d.source_type = :source_type)
  ORDER BY c.embedding <=> CAST(:query_embedding AS vector)
  LIMIT :candidate_limit
),
fused AS (
  SELECT
    COALESCE(f.chunk_id, v.chunk_id) AS chunk_id,
    COALESCE(f.doc_id, v.doc_id) AS doc_id,
    COALESCE(f.content, v.content) AS content,
    f.fts_rank,
    v.vector_rank,
    COALESCE(1.0 / (:rrf_k + f.fts_rank), 0.0)
      + COALESCE(1.0 / (:rrf_k + v.vector_rank), 0.0) AS rrf_score
  FROM fts f
  FULL OUTER JOIN vec v ON f.chunk_id = v.chunk_id
)
SELECT
  fused.chunk_id,
  fused.doc_id,
  CASE
    WHEN d.source_type = 'evidence' THEN d.source_ref_id
    ELSE NULL
  END AS evidence_id,
  fused.content,
  fused.fts_rank,
  fused.vector_rank,
  fused.rrf_score
FROM fused
LEFT JOIN knowledge_docs d
  ON d.workspace_id = :workspace_id AND d.id = fused.doc_id
ORDER BY fused.rrf_score DESC
LIMIT :k
"""
)

_FTS_ONLY_SQL = text(
    """
WITH
q AS (
  SELECT
    websearch_to_tsquery('english', :query) AS q_en,
    websearch_to_tsquery('spanish', :query) AS q_es
)
SELECT
  c.id AS chunk_id,
  c.knowledge_doc_id AS doc_id,
  CASE WHEN d.source_type = 'evidence' THEN d.source_ref_id ELSE NULL END AS evidence_id,
  c.content,
  ROW_NUMBER() OVER (
    ORDER BY GREATEST(
      ts_rank_cd(c.tsv, q.q_en),
      ts_rank_cd(c.tsv, q.q_es)
    ) DESC
  )::int AS fts_rank,
  NULL::int AS vector_rank,
  GREATEST(
    ts_rank_cd(c.tsv, q.q_en),
    ts_rank_cd(c.tsv, q.q_es)
  )::float AS rrf_score
FROM knowledge_chunks c
CROSS JOIN q
INNER JOIN knowledge_docs d
  ON d.workspace_id = c.workspace_id AND d.id = c.knowledge_doc_id
WHERE c.workspace_id = :workspace_id
  AND d.source_type <> 'study_brief'
  AND (c.tsv @@ q.q_en OR c.tsv @@ q.q_es)
  AND (NOT :apply_doc_id OR c.knowledge_doc_id = :doc_id)
  AND (NOT :apply_source_type OR d.source_type = :source_type)
ORDER BY rrf_score DESC
LIMIT :k
"""
)

_VECTOR_ONLY_SQL = text(
    """
WITH vec AS (
  SELECT
    c.id AS chunk_id,
    c.knowledge_doc_id AS doc_id,
    d.source_type,
    d.source_ref_id,
    c.content,
    ROW_NUMBER() OVER (
      ORDER BY c.embedding <=> CAST(:query_embedding AS vector)
    ) AS vector_rank
  FROM knowledge_chunks c
  INNER JOIN knowledge_docs d
    ON d.workspace_id = c.workspace_id AND d.id = c.knowledge_doc_id
  WHERE c.workspace_id = :workspace_id
    AND d.source_type <> 'study_brief'
    AND c.embedding IS NOT NULL
    AND c.embedding_model = :embedding_model
    AND (NOT :apply_doc_id OR c.knowledge_doc_id = :doc_id)
    AND (NOT :apply_source_type OR d.source_type = :source_type)
  ORDER BY c.embedding <=> CAST(:query_embedding AS vector)
  LIMIT :k
)
SELECT
  chunk_id,
  doc_id,
  CASE WHEN source_type = 'evidence' THEN source_ref_id ELSE NULL END AS evidence_id,
  content,
  NULL::int AS fts_rank,
  vector_rank::int AS vector_rank,
  (1.0 / (:rrf_k + vector_rank))::float AS rrf_score
FROM vec
ORDER BY vector_rank
"""
)


def _bind_params(
    *,
    workspace_id: uuid.UUID,
    query: str,
    k: int,
    filters: SearchFilters,
    embedding_model: str | None = None,
    query_embedding: str | None = None,
    candidate_limit: int | None = None,
) -> dict[str, Any]:
    return {
        "workspace_id": workspace_id,
        "query": query,
        "k": k,
        "apply_doc_id": filters.doc_id is not None,
        "doc_id": filters.doc_id or uuid.UUID(int=0),
        "apply_source_type": filters.source_type is not None,
        "source_type": filters.source_type or "",
        "embedding_model": embedding_model,
        "query_embedding": query_embedding,
        "candidate_limit": candidate_limit or max(k * _CANDIDATE_MULTIPLIER, k),
        "rrf_k": RRF_K,
    }


def _rows_to_hits(rows: Any) -> list[Hit]:
    hits: list[Hit] = []
    for row in rows:
        mapping = row._mapping
        hits.append(
            Hit(
                chunk_id=mapping["chunk_id"],
                doc_id=mapping["doc_id"],
                evidence_id=mapping.get("evidence_id"),
                snippet=_snippet(str(mapping["content"])),
                fts_rank=mapping.get("fts_rank"),
                vector_rank=mapping.get("vector_rank"),
                rrf_score=float(mapping["rrf_score"]),
            )
        )
    return hits


async def hybrid_search(
    ctx: SearchContext,
    query: str,
    k: int,
    filters: SearchFilters | None = None,
) -> list[Hit]:
    return await knowledge_search(ctx, query, k, filters, mode=SearchMode.HYBRID)


async def knowledge_search(
    ctx: SearchContext,
    query: str,
    k: int,
    filters: SearchFilters | None = None,
    *,
    mode: SearchMode = SearchMode.HYBRID,
) -> list[Hit]:
    if k < 1:
        return []
    active_filters = filters or SearchFilters()
    stripped = query.strip()
    if not stripped:
        return []

    embedding_model: str | None = None
    query_embedding: str | None = None
    if mode in {SearchMode.HYBRID, SearchMode.VECTOR}:
        llm_ctx = LlmCallContext(
            session=ctx.session,
            workspace_id=ctx.workspace_id,
            user_id=ctx.user_id,
        )
        embeddings, embedding_model = await get_embeddings(llm_ctx)
        vector = await asyncio.to_thread(embeddings.embed_query, stripped)
        query_embedding = _vector_literal(vector)
        await ctx.session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))

    if mode == SearchMode.FTS:
        fts_params = _bind_params(
            workspace_id=ctx.workspace_id,
            query=stripped,
            k=k,
            filters=active_filters,
        )
        result = await ctx.session.execute(_FTS_ONLY_SQL, fts_params)
        return _rows_to_hits(result.fetchall())

    if mode == SearchMode.VECTOR:
        assert embedding_model is not None and query_embedding is not None
        result = await ctx.session.execute(
            _VECTOR_ONLY_SQL,
            _bind_params(
                workspace_id=ctx.workspace_id,
                query=stripped,
                k=k,
                filters=active_filters,
                embedding_model=embedding_model,
                query_embedding=query_embedding,
            ),
        )
        return _rows_to_hits(result.fetchall())

    assert embedding_model is not None and query_embedding is not None
    result = await ctx.session.execute(
        _HYBRID_SQL,
        _bind_params(
            workspace_id=ctx.workspace_id,
            query=stripped,
            k=k,
            filters=active_filters,
            embedding_model=embedding_model,
            query_embedding=query_embedding,
        ),
    )
    return _rows_to_hits(result.fetchall())
