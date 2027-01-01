"""Knowledge document CRUD and ingestion enqueue."""

from __future__ import annotations

import uuid

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.core.config import get_settings
from multiagent_os.db.models import KnowledgeChunk, KnowledgeDoc, TaskQueue
from multiagent_os.knowledge.document_parse import (
    DocumentParseError,
    parse_document_bytes,
    sniff_media_type,
)
from multiagent_os.knowledge.import_service import read_upload_bounded
from multiagent_os.knowledge.ingest_service import (
    KNOWLEDGE_INGEST_TASK,
    knowledge_ingest_idempotency_key,
)

_SOURCE_FORMATS = frozenset({"text", "markdown"})


async def enqueue_knowledge_ingest(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    doc_id: uuid.UUID,
) -> None:
    key = knowledge_ingest_idempotency_key(doc_id)
    pending = await session.scalar(
        select(TaskQueue.id).where(
            TaskQueue.task_type == KNOWLEDGE_INGEST_TASK,
            TaskQueue.idempotency_key == key,
            TaskQueue.status.in_(("pending", "processing")),
        )
    )
    if pending is not None:
        return
    session.add(
        TaskQueue(
            workspace_id=workspace_id,
            task_type=KNOWLEDGE_INGEST_TASK,
            resource_id=doc_id,
            status="pending",
            idempotency_key=key,
        )
    )


async def create_text_doc(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    title: str,
    body: str,
    source_format: str = "markdown",
    source_type: str = "pasted_text",
) -> KnowledgeDoc:
    fmt = source_format if source_format in _SOURCE_FORMATS else "text"
    row = KnowledgeDoc(
        workspace_id=workspace_id,
        title=title,
        body_text=body,
        source_type=source_type,
        source_format=fmt,
        ingestion_status="pending",
    )
    session.add(row)
    await session.flush()
    await enqueue_knowledge_ingest(session, workspace_id=workspace_id, doc_id=row.id)
    return row


async def create_pdf_doc(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    title: str,
    file: UploadFile,
) -> KnowledgeDoc:
    settings = get_settings()
    raw = await read_upload_bounded(file, max_bytes=settings.import_max_bytes)
    media_type = sniff_media_type(raw, file.content_type)
    if media_type != "application/pdf":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="PDF required")
    try:
        parsed = parse_document_bytes(
            raw,
            media_type=media_type,
            max_pages=settings.import_max_pdf_pages,
        )
    except DocumentParseError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    row = KnowledgeDoc(
        workspace_id=workspace_id,
        title=title,
        body_text=parsed.full_text,
        source_type="pdf",
        source_format="text",
        ingestion_status="pending",
    )
    session.add(row)
    await session.flush()
    await enqueue_knowledge_ingest(session, workspace_id=workspace_id, doc_id=row.id)
    return row


async def delete_knowledge_doc(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    doc_id: uuid.UUID,
) -> None:
    doc = await session.scalar(
        select(KnowledgeDoc).where(
            KnowledgeDoc.workspace_id == workspace_id,
            KnowledgeDoc.id == doc_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    await session.execute(
        delete(KnowledgeChunk).where(
            KnowledgeChunk.workspace_id == workspace_id,
            KnowledgeChunk.knowledge_doc_id == doc_id,
        )
    )
    await session.delete(doc)
