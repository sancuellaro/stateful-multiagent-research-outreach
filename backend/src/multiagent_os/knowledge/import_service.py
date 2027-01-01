"""Create and process document imports into draft evidences."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.core.config import Settings, get_settings
from multiagent_os.db.models import DocumentImport, Evidence, TaskQueue
from multiagent_os.knowledge.document_parse import (
    DocumentParseError,
    parse_document_bytes,
)
from multiagent_os.knowledge.extract import extract_evidence_candidates
from multiagent_os.knowledge.validation import validate_candidate

ALLOWED_EXTENSIONS = {".pdf", ".md", ".markdown", ".txt"}
_IMPORT_TASK = "document_import"


@dataclass(frozen=True)
class ImportProcessingStats:
    created: int
    dropped_quote: int
    flagged_numbers: int


async def read_upload_bounded(file: UploadFile, *, max_bytes: int) -> bytes:
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Filename required")
    suffix = ""
    for ext in ALLOWED_EXTENSIONS:
        if file.filename.lower().endswith(ext):
            suffix = ext
            break
    if not suffix:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Allowed types: PDF, Markdown, or plain text",
        )
    chunks: list[bytes] = []
    total = 0
    while True:
        part = await file.read(65536)
        if not part:
            break
        total += len(part)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Upload exceeds size limit",
            )
        chunks.append(part)
    raw = b"".join(chunks)
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty upload")
    return raw


async def enqueue_document_import(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    filename: str,
    media_type: str,
    raw: bytes,
) -> DocumentImport:
    row = DocumentImport(
        workspace_id=workspace_id,
        filename=filename,
        media_type=media_type,
        byte_size=len(raw),
        status="pending",
        file_bytes=raw,
        created_by_user_id=user_id,
    )
    session.add(row)
    await session.flush()
    session.add(
        TaskQueue(
            workspace_id=workspace_id,
            task_type=_IMPORT_TASK,
            resource_id=row.id,
            status="pending",
        )
    )
    return row


async def _parse_with_timeout(
    raw: bytes,
    *,
    media_type: str,
    settings: Settings,
) -> Any:
    loop = asyncio.get_running_loop()
    return await asyncio.wait_for(
        loop.run_in_executor(
            None,
            lambda: parse_document_bytes(
                raw,
                media_type=media_type,
                max_pages=settings.import_max_pdf_pages,
            ),
        ),
        timeout=settings.import_parse_timeout_seconds,
    )


async def process_document_import(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    import_id: uuid.UUID,
    settings: Settings | None = None,
) -> ImportProcessingStats:
    cfg = settings or get_settings()
    doc = await session.scalar(
        select(DocumentImport).where(
            DocumentImport.workspace_id == workspace_id,
            DocumentImport.id == import_id,
        )
    )
    if doc is None:
        msg = "Import not found"
        raise LookupError(msg)
    if doc.status in {"completed", "failed"}:
        return ImportProcessingStats(created=0, dropped_quote=0, flagged_numbers=0)

    doc.status = "processing"
    await session.flush()

    try:
        parsed = await _parse_with_timeout(doc.file_bytes, media_type=doc.media_type, settings=cfg)
        doc.parsed_text = parsed.full_text
        doc.page_count = parsed.page_count
        extraction = await extract_evidence_candidates(
            session,
            workspace_id=workspace_id,
            user_id=doc.created_by_user_id,
            document_text=parsed.full_text,
        )
        created = 0
        dropped_quote = 0
        flagged_numbers = 0
        for candidate in extraction.candidates:
            outcome = validate_candidate(candidate, parsed.full_text)
            if outcome.dropped or outcome.accepted is None:
                dropped_quote += 1
                continue
            flags = list(outcome.flags)
            if flags:
                flagged_numbers += 1
            evidence = Evidence(
                workspace_id=workspace_id,
                document_import_id=doc.id,
                title=outcome.accepted.title,
                organization=outcome.accepted.organization,
                status="draft",
                source_quote=outcome.accepted.source_quote,
                page=outcome.accepted.page,
                start_date=outcome.accepted.start_date,
                end_date=outcome.accepted.end_date,
                summary=outcome.accepted.summary,
                validation_flags=flags or None,
            )
            session.add(evidence)
            created += 1
        doc.status = "completed"
        doc.result_json = {
            "candidates_total": len(extraction.candidates),
            "created": created,
            "dropped_quote": dropped_quote,
            "flagged_numbers": flagged_numbers,
        }
        doc.error_message = None
    except (DocumentParseError, TimeoutError) as exc:
        doc.status = "failed"
        doc.error_message = str(exc)[:512]
        doc.result_json = None
    await session.flush()
    return ImportProcessingStats(
        created=doc.result_json.get("created", 0) if doc.result_json else 0,
        dropped_quote=doc.result_json.get("dropped_quote", 0) if doc.result_json else 0,
        flagged_numbers=doc.result_json.get("flagged_numbers", 0) if doc.result_json else 0,
    )
