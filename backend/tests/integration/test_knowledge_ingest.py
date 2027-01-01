"""Integration tests for knowledge ingestion."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from multiagent_os.db.models import KnowledgeChunk, KnowledgeDoc, TaskQueue
from multiagent_os.db.session import tenant_session
from multiagent_os.knowledge.docs_service import create_text_doc, delete_knowledge_doc
from multiagent_os.knowledge.ingest_service import KNOWLEDGE_INGEST_TASK, process_knowledge_ingest
from multiagent_os.worker.task_queue import claim_next_task, complete_task, fail_task

pytestmark = pytest.mark.integration

_SAMPLE = """# Notes

## Idea

Build a searchable knowledge base with pgvector.
"""


async def test_ingest_idempotent_by_content_hash(
    admin_engine: AsyncEngine,
    isolation_fixtures,
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        doc = await create_text_doc(
            session,
            workspace_id=fixtures.tenant_a.workspace_id,
            title="Notes",
            body=_SAMPLE,
        )
        doc_id = doc.id

    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        created = await process_knowledge_ingest(
            session,
            workspace_id=fixtures.tenant_a.workspace_id,
            doc_id=doc_id,
        )
        count_first = await session.scalar(
            select(func.count())
            .select_from(KnowledgeChunk)
            .where(
                KnowledgeChunk.workspace_id == fixtures.tenant_a.workspace_id,
                KnowledgeChunk.knowledge_doc_id == doc_id,
            )
        )

    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        created_again = await process_knowledge_ingest(
            session,
            workspace_id=fixtures.tenant_a.workspace_id,
            doc_id=doc_id,
        )
        count_second = await session.scalar(
            select(func.count())
            .select_from(KnowledgeChunk)
            .where(
                KnowledgeChunk.workspace_id == fixtures.tenant_a.workspace_id,
                KnowledgeChunk.knowledge_doc_id == doc_id,
            )
        )

    assert created >= 1
    assert created_again == 0
    assert count_first == count_second


async def test_delete_doc_removes_chunks(
    admin_engine: AsyncEngine,
    isolation_fixtures,
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        doc = await create_text_doc(
            session,
            workspace_id=fixtures.tenant_a.workspace_id,
            title="Temp",
            body="Short note body.",
        )
        doc_id = doc.id
        await process_knowledge_ingest(
            session,
            workspace_id=fixtures.tenant_a.workspace_id,
            doc_id=doc_id,
        )
        await delete_knowledge_doc(
            session, workspace_id=fixtures.tenant_a.workspace_id, doc_id=doc_id
        )
        remaining = await session.scalar(
            select(func.count())
            .select_from(KnowledgeChunk)
            .where(
                KnowledgeChunk.knowledge_doc_id == doc_id,
            )
        )
    assert remaining == 0


async def test_task_retry_backoff(admin_engine: AsyncEngine, isolation_fixtures) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    task_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    async with AsyncSession(admin_engine) as session, session.begin():
        await session.execute(
            delete(TaskQueue).where(
                TaskQueue.task_type == KNOWLEDGE_INGEST_TASK,
                TaskQueue.status == "pending",
            )
        )
        session.add(
            KnowledgeDoc(
                id=doc_id,
                workspace_id=fixtures.tenant_a.workspace_id,
                title="Retry",
                body_text="x",
            )
        )
        session.add(
            TaskQueue(
                id=task_id,
                workspace_id=fixtures.tenant_a.workspace_id,
                task_type=KNOWLEDGE_INGEST_TASK,
                resource_id=doc_id,
                status="pending",
            )
        )

    async with AsyncSession(admin_engine) as session, session.begin():
        claimed = await claim_next_task(session, task_type=KNOWLEDGE_INGEST_TASK)
        assert claimed is not None
        assert claimed.task_id == task_id
        await fail_task(
            session,
            claimed.task_id,
            attempts=claimed.attempts,
            error="boom",
            max_attempts=3,
        )

    async with AsyncSession(admin_engine) as session:
        row = await session.scalar(select(TaskQueue).where(TaskQueue.id == task_id))
        assert row is not None
        assert row.status == "pending"
        assert row.attempts == 1
        assert row.last_error == "boom"

    async with AsyncSession(admin_engine) as session, session.begin():
        claimed2 = await claim_next_task(session, task_type=KNOWLEDGE_INGEST_TASK)
        assert claimed2 is None

    async with AsyncSession(admin_engine) as session, session.begin():
        await complete_task(session, task_id)
