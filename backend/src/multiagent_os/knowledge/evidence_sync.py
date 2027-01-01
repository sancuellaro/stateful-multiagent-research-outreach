"""Sync verified/archived evidences into the knowledge base."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import Evidence, KnowledgeDoc
from multiagent_os.knowledge.docs_service import delete_knowledge_doc, enqueue_knowledge_ingest
from multiagent_os.opportunities.scoring import mark_scores_stale_for_workspace


def _evidence_body(evidence: Evidence) -> str:
    lines = [
        f"# {evidence.title}",
        f"Organization: {evidence.organization}",
    ]
    if evidence.start_date or evidence.end_date:
        lines.append(f"Dates: {evidence.start_date} — {evidence.end_date}")
    if evidence.summary:
        lines.append(f"\n{evidence.summary}")
    if evidence.source_quote:
        lines.append(f'\n> "{evidence.source_quote}"')
    return "\n".join(lines)


async def _doc_for_evidence(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    evidence_id: uuid.UUID,
) -> KnowledgeDoc | None:
    return await session.scalar(
        select(KnowledgeDoc).where(
            KnowledgeDoc.workspace_id == workspace_id,
            KnowledgeDoc.source_type == "evidence",
            KnowledgeDoc.source_ref_id == evidence_id,
        )
    )


async def sync_verified_evidence(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    evidence: Evidence,
) -> KnowledgeDoc:
    body = _evidence_body(evidence)
    existing = await _doc_for_evidence(session, workspace_id=workspace_id, evidence_id=evidence.id)
    if existing is None:
        doc = KnowledgeDoc(
            workspace_id=workspace_id,
            title=evidence.title,
            body_text=body,
            source_type="evidence",
            source_ref_id=evidence.id,
            source_format="markdown",
            ingestion_status="pending",
        )
        session.add(doc)
        await session.flush()
    else:
        doc = existing
        doc.title = evidence.title
        doc.body_text = body
        doc.ingestion_status = "pending"
    await enqueue_knowledge_ingest(session, workspace_id=workspace_id, doc_id=doc.id)
    await mark_scores_stale_for_workspace(session, workspace_id=workspace_id)
    return doc


async def remove_evidence_knowledge(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    evidence_id: uuid.UUID,
) -> None:
    doc = await _doc_for_evidence(session, workspace_id=workspace_id, evidence_id=evidence_id)
    if doc is None:
        return
    await delete_knowledge_doc(session, workspace_id=workspace_id, doc_id=doc.id)
