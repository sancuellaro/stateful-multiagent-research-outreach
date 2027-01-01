"""Integration tests for hybrid knowledge search."""

from __future__ import annotations

import uuid

import pytest

from multiagent_os.db.session import tenant_session
from multiagent_os.knowledge.docs_service import create_text_doc
from multiagent_os.knowledge.ingest_service import process_knowledge_ingest
from multiagent_os.knowledge.search import (
    SearchContext,
    SearchFilters,
    SearchMode,
    hybrid_search,
    knowledge_search,
)

pytestmark = pytest.mark.integration

_CORPUS = """# Note
## Payments
payment APIs power checkout flows.
"""


async def _seed_doc(workspace_id: uuid.UUID) -> uuid.UUID:
    async with tenant_session(workspace_id) as session:
        doc = await create_text_doc(
            session,
            workspace_id=workspace_id,
            title="Search fixture",
            body=_CORPUS,
            source_format="markdown",
        )
        doc_id = doc.id
        await process_knowledge_ingest(session, workspace_id=workspace_id, doc_id=doc_id)
    return doc_id


async def test_hybrid_search_tenant_scoped(isolation_fixtures) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    await _seed_doc(fixtures.tenant_a.workspace_id)

    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        ctx = SearchContext(session=session, workspace_id=fixtures.tenant_a.workspace_id)
        hits = await hybrid_search(ctx, "payment APIs", 5, SearchFilters())
        assert hits
        assert all(
            hit.snippet  # noqa: B101 — assert for test clarity
            for hit in hits
        )

    async with tenant_session(fixtures.tenant_b.workspace_id) as session:
        ctx = SearchContext(session=session, workspace_id=fixtures.tenant_b.workspace_id)
        foreign = await hybrid_search(ctx, "payment APIs", 5, SearchFilters())
        assert foreign == []


async def test_fts_mode_finds_lexical_match(
    isolation_fixtures,
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    await _seed_doc(fixtures.tenant_a.workspace_id)

    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        ctx = SearchContext(session=session, workspace_id=fixtures.tenant_a.workspace_id)
        hits = await knowledge_search(ctx, "payment APIs", 3, SearchFilters(), mode=SearchMode.FTS)
        assert any("payment" in hit.snippet.lower() for hit in hits)
