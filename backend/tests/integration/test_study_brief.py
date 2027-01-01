"""Study brief and knowledge gap integration tests."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from multiagent_os.db.models import KnowledgeChunk, KnowledgeDoc
from multiagent_os.db.session import tenant_session
from multiagent_os.knowledge.citations import (
    InvalidChunkCitationError,
    validate_study_brief_citations,
)
from multiagent_os.knowledge.docs_service import create_text_doc
from multiagent_os.knowledge.ingest_service import content_hash, process_knowledge_ingest
from multiagent_os.knowledge.search import (
    SearchContext,
    SearchFilters,
    SearchMode,
    hybrid_search,
    knowledge_search,
)
from multiagent_os.knowledge.source_types import STUDY_BRIEF_SOURCE_TYPE
from multiagent_os.knowledge.study_brief import save_study_brief
from multiagent_os.knowledge.study_brief_schemas import LabeledParagraph, StudyBriefContent

pytestmark = pytest.mark.integration

_SEED_MARKER = "zzstudybriefmarker99"
_BRIEF_ONLY_MARKER = "zzbriefonlymarker88"


async def _seed_searchable(isolation_fixtures) -> uuid.UUID:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    body = f"# Notes\n\n## Payments\n\npayment APIs and {_SEED_MARKER} flows.\n"
    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        doc = await create_text_doc(
            session,
            workspace_id=fixtures.tenant_a.workspace_id,
            title="Payments notes",
            body=body,
        )
        doc_id = doc.id
        await process_knowledge_ingest(
            session, workspace_id=fixtures.tenant_a.workspace_id, doc_id=doc_id
        )
    return fixtures.tenant_a.workspace_id


async def test_invalid_chunk_ids_rejected(isolation_fixtures) -> None:
    workspace_id = await _seed_searchable(isolation_fixtures)
    bogus = uuid.uuid4()
    content = StudyBriefContent(
        opportunity_title="Role",
        key_concepts=[
            LabeledParagraph(
                source="my_knowledge",
                text="Backed by notes",
                chunk_ids=[bogus],
            )
        ],
        from_your_material=[
            LabeledParagraph(
                source="my_knowledge",
                text="Material",
                chunk_ids=[bogus],
            )
        ],
        interview_questions=[
            LabeledParagraph(source="model_general", text="What is an API?", chunk_ids=[]),
        ],
        practice_exercise=LabeledParagraph(
            source="model_general",
            text="Practice for 60 minutes.",
            chunk_ids=[],
        ),
        open_questions=[
            LabeledParagraph(source="model_general", text="Verify rate limits.", chunk_ids=[]),
        ],
    )
    async with tenant_session(workspace_id) as session:
        with pytest.raises(InvalidChunkCitationError):
            await validate_study_brief_citations(
                session, workspace_id=workspace_id, content=content
            )


async def test_study_brief_excluded_from_search(isolation_fixtures) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    brief_chunk_id: uuid.UUID
    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        brief = KnowledgeDoc(
            workspace_id=fixtures.tenant_a.workspace_id,
            title="Brief",
            body_text="{}",
            source_type=STUDY_BRIEF_SOURCE_TYPE,
            source_format="json",
            ingestion_status="skipped",
        )
        session.add(brief)
        await session.flush()
        chunk = KnowledgeChunk(
            workspace_id=fixtures.tenant_a.workspace_id,
            knowledge_doc_id=brief.id,
            content=f"Only in brief {_BRIEF_ONLY_MARKER}",
            content_hash=content_hash(_BRIEF_ONLY_MARKER),
            chunk_index=0,
            chunk_metadata={},
        )
        session.add(chunk)
        await session.flush()
        brief_chunk_id = chunk.id

    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        ctx = SearchContext(session=session, workspace_id=fixtures.tenant_a.workspace_id)
        fts_hits = await knowledge_search(
            ctx,
            _BRIEF_ONLY_MARKER,
            5,
            SearchFilters(),
            mode=SearchMode.FTS,
        )
        assert fts_hits == []
        hybrid_hits = await hybrid_search(ctx, _BRIEF_ONLY_MARKER, 5, SearchFilters())
        assert all(hit.chunk_id != brief_chunk_id for hit in hybrid_hits)


async def test_study_brief_never_returned_as_evidence(isolation_fixtures) -> None:
    workspace_id = await _seed_searchable(isolation_fixtures)
    brief_chunk_id: uuid.UUID
    brief_doc_id: uuid.UUID
    fake_evidence_ref = uuid.uuid4()
    async with tenant_session(workspace_id) as session:
        brief = KnowledgeDoc(
            workspace_id=workspace_id,
            title="Brief",
            body_text="{}",
            source_type=STUDY_BRIEF_SOURCE_TYPE,
            source_format="json",
            ingestion_status="skipped",
            source_ref_id=fake_evidence_ref,
        )
        session.add(brief)
        await session.flush()
        brief_doc_id = brief.id
        brief_chunk = KnowledgeChunk(
            workspace_id=workspace_id,
            knowledge_doc_id=brief.id,
            content=f"brief claims payment APIs {_BRIEF_ONLY_MARKER}b",
            content_hash=content_hash(f"{_BRIEF_ONLY_MARKER}b"),
            chunk_index=0,
            chunk_metadata={},
        )
        session.add(brief_chunk)
        await session.flush()
        brief_chunk_id = brief_chunk.id

    async with tenant_session(workspace_id) as session:
        ctx = SearchContext(session=session, workspace_id=workspace_id)
        hits = await hybrid_search(ctx, "payment APIs", 10, SearchFilters())
        assert all(hit.chunk_id != brief_chunk_id for hit in hits)
        assert all(hit.doc_id != brief_doc_id for hit in hits)
        for hit in hits:
            if hit.evidence_id is not None:
                assert hit.evidence_id != fake_evidence_ref
                doc = await session.scalar(
                    select(KnowledgeDoc).where(
                        KnowledgeDoc.workspace_id == workspace_id,
                        KnowledgeDoc.source_ref_id == hit.evidence_id,
                    )
                )
                if doc is not None:
                    assert doc.source_type == "evidence"


async def test_save_study_brief_with_valid_chunk(isolation_fixtures) -> None:
    workspace_id = await _seed_searchable(isolation_fixtures)
    async with tenant_session(workspace_id) as session:
        chunk_id = await session.scalar(select(KnowledgeChunk.id).limit(1))
        assert chunk_id is not None
        content = StudyBriefContent(
            opportunity_title="Payments role",
            key_concepts=[
                LabeledParagraph(
                    source="model_general",
                    text="Payment APIs route money.",
                    chunk_ids=[],
                )
            ],
            from_your_material=[
                LabeledParagraph(
                    source="my_knowledge",
                    text="You documented payment APIs.",
                    chunk_ids=[chunk_id],
                )
            ],
            interview_questions=[
                LabeledParagraph(
                    source="model_general",
                    text="How do you design idempotent webhooks?",
                    chunk_ids=[],
                )
            ],
            practice_exercise=LabeledParagraph(
                source="model_general",
                text="Sketch a 90-minute payment flow review.",
                chunk_ids=[],
            ),
            open_questions=[
                LabeledParagraph(
                    source="model_general",
                    text="Confirm PCI scope with the team.",
                    chunk_ids=[],
                )
            ],
        )
        doc = await save_study_brief(session, workspace_id=workspace_id, content=content)
        assert doc.source_type == STUDY_BRIEF_SOURCE_TYPE
        assert doc.ingestion_status == "skipped"
