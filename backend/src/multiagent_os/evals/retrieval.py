"""Retrieval eval: FTS-only vs vector-only vs hybrid on a synthetic EN/ES corpus."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from multiagent_os.core.config import get_settings
from multiagent_os.db.models import Workspace
from multiagent_os.db.session import reset_engine_cache, tenant_session
from multiagent_os.knowledge.docs_service import create_text_doc
from multiagent_os.knowledge.ingest_service import process_knowledge_ingest
from multiagent_os.knowledge.search import (
    SearchContext,
    SearchFilters,
    SearchMode,
    knowledge_search,
)

_CORPUS = Path(__file__).resolve().parent / "fixtures" / "eval_corpus.md"

_RRF_K = 60


@dataclass(frozen=True)
class EvalQuery:
    query: str
    label: str
    expect_substrings: tuple[str, ...]


QUERIES: tuple[EvalQuery, ...] = (
    EvalQuery("payment APIs microservices", "en-payments", ("payment APIs",)),
    EvalQuery("pgvector HNSW index", "en-pgvector", ("pgvector", "HNSW")),
    EvalQuery("tenant isolation row level security", "en-rls", ("row level security",)),
    EvalQuery("on-call incident postmortem", "en-oncall", ("postmortem",)),
    EvalQuery("machine learning embeddings", "en-embeddings", ("embeddings",)),
    EvalQuery("kubernetes autoscaling", "en-k8s", ("Kubernetes",)),
    EvalQuery("APIs de pagos microservicios", "es-payments", ("APIs de pagos",)),
    EvalQuery("índice HNSW pgvector", "es-pgvector", ("pgvector", "HNSW")),
    EvalQuery("aislamiento entre inquilinos", "es-rls", ("inquilinos",)),
    EvalQuery("postmortem de incidentes", "es-oncall", ("postmortem",)),
    EvalQuery("incrustaciones de texto", "es-embeddings", ("incrustaciones",)),
    EvalQuery("escalado automático kubernetes", "es-k8s", ("Kubernetes",)),
)


def _recall_at_k(hits_snippets: list[str], expect: tuple[str, ...], k: int = 5) -> float:
    top = hits_snippets[:k]
    for needle in expect:
        if any(needle.lower() in snippet.lower() for snippet in top):
            return 1.0
    return 0.0


def _mrr(hits_snippets: list[str], expect: tuple[str, ...]) -> float:
    for rank, snippet in enumerate(hits_snippets, start=1):
        if any(needle.lower() in snippet.lower() for needle in expect):
            return 1.0 / rank
    return 0.0


async def _ensure_corpus(workspace_id: uuid.UUID) -> uuid.UUID:
    body = _CORPUS.read_text(encoding="utf-8")
    async with tenant_session(workspace_id) as session:
        doc = await create_text_doc(
            session,
            workspace_id=workspace_id,
            title="Eval corpus",
            body=body,
            source_format="markdown",
            source_type="pasted_text",
        )
        doc_id = doc.id
    async with tenant_session(workspace_id) as session:
        await process_knowledge_ingest(session, workspace_id=workspace_id, doc_id=doc_id)
    return doc_id


async def _run_mode(
    workspace_id: uuid.UUID,
    mode: SearchMode,
) -> dict[str, dict[str, float]]:
    metrics: dict[str, dict[str, float]] = {}
    async with tenant_session(workspace_id) as session:
        ctx = SearchContext(session=session, workspace_id=workspace_id)
        for item in QUERIES:
            hits = await knowledge_search(ctx, item.query, 5, SearchFilters(), mode=mode)
            snippets = [hit.snippet for hit in hits]
            metrics[item.label] = {
                "recall_at_5": _recall_at_k(snippets, item.expect_substrings, k=5),
                "mrr": _mrr(snippets, item.expect_substrings),
            }
    return metrics


def _aggregate(metrics: dict[str, dict[str, float]]) -> dict[str, float]:
    if not metrics:
        return {"recall_at_5": 0.0, "mrr": 0.0}
    count = len(metrics)
    return {
        "recall_at_5": sum(row["recall_at_5"] for row in metrics.values()) / count,
        "mrr": sum(row["mrr"] for row in metrics.values()) / count,
    }


def _admin_async_url() -> str:
    host = os.environ.get("POSTGRES_HOST", "127.0.0.1")
    port = os.environ["POSTGRES_PORT"]
    db = os.environ["POSTGRES_DB"]
    user = os.environ.get("MULTIAGENT_ADMIN_DB_USER", "multiagent_admin")
    password = os.environ.get("MULTIAGENT_ADMIN_DB_PASSWORD", os.environ["DB_APP_PASSWORD"])
    return f"postgresql+psycopg://{user}:{password}@{host}:{port}/{db}"


def _normalize_database_url() -> None:
    """psycopg async driver avoids session clashes when embeddings run in a worker thread."""
    url = os.environ.get("DATABASE_URL", "")
    if "+asyncpg" in url:
        os.environ["DATABASE_URL"] = url.replace("+asyncpg", "+psycopg", 1)


async def _main_async() -> int:
    _normalize_database_url()
    get_settings.cache_clear()
    reset_engine_cache()
    settings = get_settings()
    provider = settings.llm_provider.strip().lower()
    mock_mode = provider == "mock"

    workspace_id = uuid.uuid4()
    admin_engine = create_async_engine(_admin_async_url(), pool_pre_ping=True)
    async with AsyncSession(admin_engine) as session, session.begin():
        session.add(
            Workspace(
                id=workspace_id,
                name="retrieval-eval",
                slug=f"retrieval-eval-{workspace_id.hex[:8]}",
            )
        )
    await admin_engine.dispose()

    await _ensure_corpus(workspace_id)

    results: dict[str, dict[str, float]] = {}
    for mode in (SearchMode.FTS, SearchMode.VECTOR, SearchMode.HYBRID):
        per_query = await _run_mode(workspace_id, mode)
        results[mode.value] = _aggregate(per_query)

    payload = {
        "workspace_id": str(workspace_id),
        "provider": provider,
        "rrf_k": _RRF_K,
        "mock_semantics": mock_mode,
        "modes": results,
    }
    print(json.dumps(payload, indent=2))
    if mock_mode:
        print(
            "\nNOTE: LLM_PROVIDER=mock — vector-only and hybrid semantic ranks are "
            "deterministic hashes, not meaningful relevance. FTS-only metrics are authoritative.",
            file=sys.stderr,
        )
    return 0


def main() -> None:
    if os.environ.get("EVAL_LIVE") == "1":
        os.environ.setdefault("LLM_PROVIDER", os.environ.get("LLM_PROVIDER", "openai"))
    raise SystemExit(asyncio.run(_main_async()))


if __name__ == "__main__":
    main()
