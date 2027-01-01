"""Human review actions for imported draft evidences."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import DocumentImport, Evidence
from multiagent_os.knowledge.evidence_sync import remove_evidence_knowledge, sync_verified_evidence
from multiagent_os.knowledge.validation import quote_found_in_document

_VERIFIED_STATUS = "verified"
_ALLOWED_ACTIONS = frozenset({"accept", "edit", "discard", "verify", "archive"})


def _ranges_overlap(
    a_start: date | None,
    a_end: date | None,
    b_start: date | None,
    b_end: date | None,
) -> bool:
    if a_start is None and a_end is None:
        return b_start is None and b_end is None
    if b_start is None and b_end is None:
        return False
    a_lo = a_start or a_end
    a_hi = a_end or a_start
    b_lo = b_start or b_end
    b_hi = b_end or b_start
    if a_lo is None or a_hi is None or b_lo is None or b_hi is None:
        return False
    return a_lo <= b_hi and b_lo <= a_hi


async def _source_text(session: AsyncSession, evidence: Evidence) -> str:
    if evidence.document_import_id is None:
        return ""
    doc = await session.scalar(
        select(DocumentImport).where(
            DocumentImport.workspace_id == evidence.workspace_id,
            DocumentImport.id == evidence.document_import_id,
        )
    )
    return doc.parsed_text if doc and doc.parsed_text else ""


async def merge_duplicate_evidences(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    primary: Evidence,
) -> int:
    """Discard other draft/accepted rows matching organization, title, and date overlap."""
    org_key = primary.organization.strip().lower()
    title_key = primary.title.strip().lower()
    duplicates = await session.scalars(
        select(Evidence).where(
            Evidence.workspace_id == workspace_id,
            Evidence.id != primary.id,
            Evidence.status.in_(("draft", "accepted")),
        )
    )
    merged = 0
    for other in duplicates:
        if other.organization.strip().lower() != org_key:
            continue
        if other.title.strip().lower() != title_key:
            continue
        if not _ranges_overlap(
            primary.start_date,
            primary.end_date,
            other.start_date,
            other.end_date,
        ):
            continue
        other.status = "discarded"
        merged += 1
    return merged


async def review_evidence(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    evidence_id: uuid.UUID,
    action: str,
    title: str | None = None,
    organization: str | None = None,
    source_quote: str | None = None,
    page: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    summary: str | None = None,
) -> Evidence:
    if action not in _ALLOWED_ACTIONS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid action")

    evidence = await session.scalar(
        select(Evidence).where(
            Evidence.workspace_id == workspace_id,
            Evidence.id == evidence_id,
        )
    )
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found")

    if action == "discard":
        evidence.status = "discarded"
        await remove_evidence_knowledge(
            session,
            workspace_id=workspace_id,
            evidence_id=evidence.id,
        )
        return evidence

    if action == "archive":
        evidence.status = "archived"
        await remove_evidence_knowledge(
            session,
            workspace_id=workspace_id,
            evidence_id=evidence.id,
        )
        return evidence

    if action == "verify":
        evidence.status = _VERIFIED_STATUS
        await sync_verified_evidence(session, workspace_id=workspace_id, evidence=evidence)
        return evidence

    if action == "edit":
        if title is not None:
            evidence.title = title
        if organization is not None:
            evidence.organization = organization
        if source_quote is not None:
            evidence.source_quote = source_quote
        if page is not None:
            evidence.page = page
        if start_date is not None:
            evidence.start_date = start_date
        if end_date is not None:
            evidence.end_date = end_date
        if summary is not None:
            evidence.summary = summary
        if evidence.source_quote:
            text = await _source_text(session, evidence)
            if text and not quote_found_in_document(evidence.source_quote, text):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="source_quote not found in import text",
                )
        evidence.status = "draft"
        return evidence

    # accept — never verified
    if evidence.status == _VERIFIED_STATUS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot accept verified evidence via import review",
        )
    evidence.status = "accepted"
    await merge_duplicate_evidences(session, workspace_id=workspace_id, primary=evidence)
    return evidence
