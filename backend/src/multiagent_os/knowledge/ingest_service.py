"""Knowledge document ingestion: chunk, embed, idempotent persistence."""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import KnowledgeChunk, KnowledgeDoc
from multiagent_os.knowledge.chunking import chunk_text
from multiagent_os.knowledge.source_types import STUDY_BRIEF_SOURCE_TYPE
from multiagent_os.llm.context import LlmCallContext
from multiagent_os.llm.router import get_embeddings

KNOWLEDGE_INGEST_TASK = "knowledge_ingest"


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _chunk_metadata(*, doc_title: str, draft: Any) -> dict[str, str]:
    return {
        "title": doc_title,
        "section_title": draft.section_title,
        "section_path": draft.section_path,
    }


async def process_knowledge_ingest(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    doc_id: uuid.UUID,
) -> int:
    doc = await session.scalar(
        select(KnowledgeDoc).where(
            KnowledgeDoc.workspace_id == workspace_id,
            KnowledgeDoc.id == doc_id,
        )
    )
    if doc is None:
        msg = "Knowledge document not found"
        raise LookupError(msg)
    if doc.source_type == STUDY_BRIEF_SOURCE_TYPE:
        doc.ingestion_status = "skipped"
        return 0
    if not doc.body_text.strip():
        await session.execute(
            delete(KnowledgeChunk).where(
                KnowledgeChunk.workspace_id == workspace_id,
                KnowledgeChunk.knowledge_doc_id == doc_id,
            )
        )
        doc.ingestion_status = "completed"
        return 0

    drafts = chunk_text(
        doc.body_text,
        doc_title=doc.title,
        source_format=doc.source_format,
    )
    seen_hashes: set[str] = set()
    for draft in drafts:
        seen_hashes.add(content_hash(draft.content))

    existing = await session.scalars(
        select(KnowledgeChunk).where(
            KnowledgeChunk.workspace_id == workspace_id,
            KnowledgeChunk.knowledge_doc_id == doc_id,
        )
    )
    for row in existing:
        if row.content_hash not in seen_hashes:
            await session.delete(row)

    ctx = LlmCallContext(session=session, workspace_id=workspace_id, task="extract")
    embeddings, model_id = await get_embeddings(ctx)

    created = 0
    texts_to_embed: list[str] = []
    drafts_to_insert: list[Any] = []

    for draft in drafts:
        digest = content_hash(draft.content)
        exists = await session.scalar(
            select(KnowledgeChunk.id).where(
                KnowledgeChunk.workspace_id == workspace_id,
                KnowledgeChunk.knowledge_doc_id == doc_id,
                KnowledgeChunk.content_hash == digest,
            )
        )
        if exists is not None:
            continue
        texts_to_embed.append(draft.content)
        drafts_to_insert.append((draft, digest))

    if texts_to_embed:
        vectors = await asyncio.to_thread(embeddings.embed_documents, texts_to_embed)
        for (draft, digest), vector in zip(drafts_to_insert, vectors, strict=True):
            session.add(
                KnowledgeChunk(
                    workspace_id=workspace_id,
                    knowledge_doc_id=doc_id,
                    content=draft.content,
                    content_hash=digest,
                    chunk_index=draft.chunk_index,
                    chunk_metadata=_chunk_metadata(doc_title=doc.title, draft=draft),
                    embedding=vector,
                    embedding_model=model_id,
                )
            )
            created += 1

    doc.ingestion_status = "completed"
    doc.last_ingested_at = datetime.now(UTC)
    return created


def knowledge_ingest_idempotency_key(doc_id: uuid.UUID) -> str:
    return f"knowledge_ingest:{doc_id}"
