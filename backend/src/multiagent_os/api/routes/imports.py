"""Document import and evidence review routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select

from multiagent_os.api.schemas.imports import (
    DocumentImportResponse,
    EvidenceResponse,
    EvidenceReviewRequest,
)
from multiagent_os.auth.dependencies import DbSession, TenantContext, verify_csrf
from multiagent_os.core.config import get_settings
from multiagent_os.db.models import DocumentImport, Evidence
from multiagent_os.knowledge.document_parse import sniff_media_type
from multiagent_os.knowledge.import_service import enqueue_document_import, read_upload_bounded
from multiagent_os.knowledge.review import review_evidence

router = APIRouter(tags=["imports"])


def _import_response(row: DocumentImport) -> DocumentImportResponse:
    return DocumentImportResponse(
        id=str(row.id),
        filename=row.filename,
        media_type=row.media_type,
        status=row.status,
        byte_size=row.byte_size,
        page_count=row.page_count,
        result_json=row.result_json,
        error_message=row.error_message,
    )


def _evidence_response(row: Evidence) -> EvidenceResponse:
    return EvidenceResponse(
        id=str(row.id),
        document_import_id=str(row.document_import_id) if row.document_import_id else None,
        title=row.title,
        organization=row.organization,
        status=row.status,
        source_quote=row.source_quote,
        page=row.page,
        start_date=row.start_date,
        end_date=row.end_date,
        summary=row.summary,
        validation_flags=row.validation_flags,
    )


@router.post("/imports", dependencies=[Depends(verify_csrf)])
async def create_import(
    ctx: TenantContext,
    session: DbSession,
    file: Annotated[UploadFile, File()],
) -> DocumentImportResponse:
    settings = get_settings()
    raw = await read_upload_bounded(file, max_bytes=settings.import_max_bytes)
    media_type = sniff_media_type(raw, file.content_type)
    row = await enqueue_document_import(
        session,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        filename=file.filename or "upload",
        media_type=media_type,
        raw=raw,
    )
    return _import_response(row)


@router.get("/imports/{import_id}")
async def get_import(
    import_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> DocumentImportResponse:
    try:
        parsed_id = uuid.UUID(import_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Import not found"
        ) from exc
    row = await session.scalar(
        select(DocumentImport).where(
            DocumentImport.workspace_id == ctx.workspace_id,
            DocumentImport.id == parsed_id,
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import not found")
    return _import_response(row)


@router.get("/evidences")
async def list_workspace_evidences(
    ctx: TenantContext,
    session: DbSession,
) -> list[EvidenceResponse]:
    rows = await session.scalars(
        select(Evidence)
        .where(Evidence.workspace_id == ctx.workspace_id)
        .order_by(Evidence.created_at.desc())
    )
    return [_evidence_response(row) for row in rows]


@router.get("/imports/{import_id}/evidences")
async def list_import_evidences(
    import_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> list[EvidenceResponse]:
    try:
        parsed_id = uuid.UUID(import_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Import not found"
        ) from exc
    import_row = await session.scalar(
        select(DocumentImport).where(
            DocumentImport.workspace_id == ctx.workspace_id,
            DocumentImport.id == parsed_id,
        )
    )
    if import_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import not found")
    rows = await session.scalars(
        select(Evidence).where(
            Evidence.workspace_id == ctx.workspace_id,
            Evidence.document_import_id == parsed_id,
        )
    )
    return [_evidence_response(row) for row in rows]


@router.post(
    "/evidences/{evidence_id}/review",
    dependencies=[Depends(verify_csrf)],
)
async def review_evidence_route(
    evidence_id: str,
    body: EvidenceReviewRequest,
    ctx: TenantContext,
    session: DbSession,
) -> EvidenceResponse:
    try:
        parsed_id = uuid.UUID(evidence_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found"
        ) from exc
    row = await review_evidence(
        session,
        workspace_id=ctx.workspace_id,
        evidence_id=parsed_id,
        action=body.action,
        title=body.title,
        organization=body.organization,
        source_quote=body.source_quote,
        page=body.page,
        start_date=body.start_date,
        end_date=body.end_date,
        summary=body.summary,
    )
    return _evidence_response(row)
