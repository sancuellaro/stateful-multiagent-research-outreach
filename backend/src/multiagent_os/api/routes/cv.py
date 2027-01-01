"""CV version read API and Document Studio."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from multiagent_os.api.schemas.cv import (
    CvApproveRequest,
    CvClaimEditRequest,
    CvDiffResponse,
    CvStudioResponse,
    CvVersionSummary,
)
from multiagent_os.auth.dependencies import DbSession, TenantContext, verify_csrf
from multiagent_os.cv.studio import CvStudioPayload
from multiagent_os.cv.studio_service import (
    approve_cv_version,
    edit_claim_and_reverify,
    export_cv_bytes,
    load_studio_for_job,
    load_studio_for_version,
)
from multiagent_os.cv.versions import diff_versions, get_version

router = APIRouter(prefix="/cv", tags=["cv"])


def _parse_uuid(value: str) -> uuid.UUID:
    return uuid.UUID(value)


def _studio_response(payload: CvStudioPayload) -> CvStudioResponse:
    dumped = payload.model_dump(mode="json")
    return CvStudioResponse.model_validate(dumped)


@router.get("/jobs/{job_id}/studio")
async def cv_studio_for_job(
    job_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> CvStudioResponse:
    payload = await load_studio_for_job(
        session,
        workspace_id=ctx.workspace_id,
        job_id=_parse_uuid(job_id),
    )
    return _studio_response(payload)


@router.get("/{version_id}/studio")
async def cv_studio_for_version(
    version_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> CvStudioResponse:
    payload = await load_studio_for_version(
        session,
        workspace_id=ctx.workspace_id,
        version_id=_parse_uuid(version_id),
    )
    return _studio_response(payload)


@router.post("/{version_id}/edit", dependencies=[Depends(verify_csrf)])
async def cv_studio_edit_claim(
    version_id: str,
    body: CvClaimEditRequest,
    ctx: TenantContext,
    session: DbSession,
) -> CvStudioResponse:
    payload = await edit_claim_and_reverify(
        session,
        workspace_id=ctx.workspace_id,
        parent_version_id=_parse_uuid(version_id),
        claim_id=body.claim_id,
        new_text=body.text,
        change_reason=body.change_reason,
    )
    return _studio_response(payload)


@router.post("/{version_id}/approve", dependencies=[Depends(verify_csrf)])
async def cv_studio_approve(
    version_id: str,
    body: CvApproveRequest,
    ctx: TenantContext,
    session: DbSession,
) -> CvStudioResponse:
    payload = await approve_cv_version(
        session,
        workspace_id=ctx.workspace_id,
        version_id=_parse_uuid(version_id),
        actor_user_id=ctx.user.id,
        content_sha256=body.content_sha256,
    )
    return _studio_response(payload)


@router.get("/{version_id}/export.pdf")
async def cv_export_pdf(
    version_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> Response:
    data, media, filename = await export_cv_bytes(
        session,
        workspace_id=ctx.workspace_id,
        version_id=_parse_uuid(version_id),
        fmt="pdf",
    )
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{version_id}/export.tex")
async def cv_export_tex(
    version_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> Response:
    data, media, filename = await export_cv_bytes(
        session,
        workspace_id=ctx.workspace_id,
        version_id=_parse_uuid(version_id),
        fmt="tex",
    )
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{version_id}")
async def get_cv_version(
    version_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> CvVersionSummary:
    row = await get_version(
        session,
        workspace_id=ctx.workspace_id,
        version_id=_parse_uuid(version_id),
    )
    return CvVersionSummary(
        id=str(row.id),
        job_id=str(row.job_id) if row.job_id else None,
        parent_version_id=str(row.parent_version_id) if row.parent_version_id else None,
        status=row.status,
        change_reason=row.change_reason,
        approval_id=str(row.approval_id) if row.approval_id else None,
        pdf_sha256=row.pdf_sha256,
        prompt_versions={str(k): str(v) for k, v in (row.prompt_versions_json or {}).items()},
        model_versions={str(k): str(v) for k, v in (row.model_versions_json or {}).items()},
    )


@router.get("/{version_id}/diff")
async def cv_version_diff(
    version_id: str,
    ctx: TenantContext,
    session: DbSession,
    base: str = Query(..., description="Base CV version id to compare against"),
) -> CvDiffResponse:
    result = await diff_versions(
        session,
        workspace_id=ctx.workspace_id,
        head_version_id=_parse_uuid(version_id),
        base_version_id=_parse_uuid(base),
    )
    return CvDiffResponse.model_validate(result.model_dump(mode="json"))
