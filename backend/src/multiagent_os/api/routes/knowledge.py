"""Knowledge base document routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select

from multiagent_os.api.schemas.knowledge import (
    GapAnalysisRequest,
    GapAnalysisResponse,
    GapItemResponse,
    KnowledgeDocCreateRequest,
    KnowledgeDocResponse,
    KnowledgeSearchHitResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    StudyBriefCreateRequest,
    StudyBriefResponse,
)
from multiagent_os.auth.dependencies import DbSession, TenantContext, verify_csrf
from multiagent_os.db.models import KnowledgeDoc
from multiagent_os.knowledge.citations import InvalidChunkCitationError
from multiagent_os.knowledge.docs_service import (
    create_pdf_doc,
    create_text_doc,
    delete_knowledge_doc,
)
from multiagent_os.knowledge.gap_analyzer import analyze_knowledge_gaps
from multiagent_os.knowledge.search import Hit, SearchContext, SearchFilters, hybrid_search
from multiagent_os.knowledge.study_brief import create_study_brief
from multiagent_os.knowledge.study_brief_schemas import GapItemResult

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


def _doc_response(row: KnowledgeDoc) -> KnowledgeDocResponse:
    return KnowledgeDocResponse(
        id=str(row.id),
        title=row.title,
        source_type=row.source_type,
        source_format=row.source_format,
        ingestion_status=row.ingestion_status,
    )


@router.post("/docs", dependencies=[Depends(verify_csrf)])
async def create_doc(
    body: KnowledgeDocCreateRequest,
    ctx: TenantContext,
    session: DbSession,
) -> KnowledgeDocResponse:
    row = await create_text_doc(
        session,
        workspace_id=ctx.workspace_id,
        title=body.title,
        body=body.body,
        source_format=body.format,
    )
    return _doc_response(row)


@router.post("/docs/upload", dependencies=[Depends(verify_csrf)])
async def upload_doc(
    ctx: TenantContext,
    session: DbSession,
    title: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
) -> KnowledgeDocResponse:
    row = await create_pdf_doc(
        session,
        workspace_id=ctx.workspace_id,
        title=title,
        file=file,
    )
    return _doc_response(row)


@router.delete("/docs/{doc_id}", dependencies=[Depends(verify_csrf)])
async def delete_doc(
    doc_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> dict[str, str]:
    try:
        parsed = uuid.UUID(doc_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        ) from exc
    await delete_knowledge_doc(session, workspace_id=ctx.workspace_id, doc_id=parsed)
    return {"status": "deleted"}


@router.get("/docs")
async def list_docs(
    ctx: TenantContext,
    session: DbSession,
) -> list[KnowledgeDocResponse]:
    rows = await session.scalars(
        select(KnowledgeDoc)
        .where(KnowledgeDoc.workspace_id == ctx.workspace_id)
        .order_by(KnowledgeDoc.created_at.desc())
    )
    return [_doc_response(row) for row in rows]


@router.get("/docs/{doc_id}")
async def get_doc(
    doc_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> KnowledgeDocResponse:
    try:
        parsed = uuid.UUID(doc_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        ) from exc
    row = await session.scalar(
        select(KnowledgeDoc).where(
            KnowledgeDoc.workspace_id == ctx.workspace_id,
            KnowledgeDoc.id == parsed,
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return _doc_response(row)


def _hit_response(hit: Hit) -> KnowledgeSearchHitResponse:
    return KnowledgeSearchHitResponse(
        chunk_id=str(hit.chunk_id),
        doc_id=str(hit.doc_id),
        evidence_id=str(hit.evidence_id) if hit.evidence_id else None,
        snippet=hit.snippet,
        fts_rank=hit.fts_rank,
        vector_rank=hit.vector_rank,
        rrf_score=hit.rrf_score,
    )


@router.post("/search", dependencies=[Depends(verify_csrf)])
async def search_knowledge(
    body: KnowledgeSearchRequest,
    ctx: TenantContext,
    session: DbSession,
) -> KnowledgeSearchResponse:
    filters = SearchFilters()
    if body.filters:
        doc_id = None
        if body.filters.doc_id:
            try:
                doc_id = uuid.UUID(body.filters.doc_id)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid doc_id filter",
                ) from exc
        filters = SearchFilters(doc_id=doc_id, source_type=body.filters.source_type)
    hits = await hybrid_search(
        SearchContext(session=session, workspace_id=ctx.workspace_id, user_id=ctx.user.id),
        body.query,
        body.k,
        filters,
    )
    return KnowledgeSearchResponse(hits=[_hit_response(hit) for hit in hits])


def _gap_item_response(item: GapItemResult) -> GapItemResponse:
    return GapItemResponse(
        topic=item.topic,
        status=item.status,
        chunk_ids=[str(cid) for cid in item.chunk_ids],
        evidence_ids=[str(eid) for eid in item.evidence_ids],
    )


@router.post("/gap-analysis", dependencies=[Depends(verify_csrf)])
async def gap_analysis(
    body: GapAnalysisRequest,
    ctx: TenantContext,
    session: DbSession,
) -> GapAnalysisResponse:
    items = await analyze_knowledge_gaps(
        session,
        workspace_id=ctx.workspace_id,
        topics=body.topics,
        user_id=ctx.user.id,
    )
    return GapAnalysisResponse(items=[_gap_item_response(item) for item in items])


@router.post("/study-briefs", dependencies=[Depends(verify_csrf)])
async def generate_study_brief_route(
    body: StudyBriefCreateRequest,
    ctx: TenantContext,
    session: DbSession,
) -> StudyBriefResponse:
    try:
        doc, content, gaps = await create_study_brief(
            session,
            workspace_id=ctx.workspace_id,
            opportunity_title=body.opportunity_title,
            topics=body.topics,
            user_id=ctx.user.id,
        )
    except InvalidChunkCitationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    return StudyBriefResponse(
        doc_id=str(doc.id),
        opportunity_title=content.opportunity_title,
        gaps=[_gap_item_response(item) for item in gaps],
        content=content.model_dump(mode="json"),
    )
