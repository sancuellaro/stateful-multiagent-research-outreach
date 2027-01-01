"""Opportunity list, detail, and manual ingest."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status

from multiagent_os.api.schemas.opportunities import (
    OpportunitySummaryResponse,
    PasteOpportunityRequest,
    PasteOpportunityResponse,
)
from multiagent_os.auth.dependencies import DbSession, TenantContext, verify_csrf
from multiagent_os.discovery.agent import evidence_keywords
from multiagent_os.discovery.service import ingest_job_manual
from multiagent_os.opportunities.query import get_opportunity, list_opportunities
from multiagent_os.opportunities.schemas import RankingPreferences
from multiagent_os.opportunities.scoring import rank_workspace_opportunities

router = APIRouter(tags=["opportunities"])


@router.get("/opportunities")
async def list_opportunity_rows(
    ctx: TenantContext,
    session: DbSession,
    min_score: float | None = Query(default=None, ge=0, le=100),
    include_filtered_out: bool = Query(default=True),
    q: str | None = Query(default=None, max_length=256),
) -> list[OpportunitySummaryResponse]:
    keywords = await evidence_keywords(session, workspace_id=ctx.workspace_id)
    await rank_workspace_opportunities(
        session,
        workspace_id=ctx.workspace_id,
        preferences=RankingPreferences(role_keywords=keywords),
        user_id=ctx.user.id,
        run_role_fit=False,
    )
    rows = await list_opportunities(
        session,
        workspace_id=ctx.workspace_id,
        min_score=min_score,
        include_filtered_out=include_filtered_out,
        query=q,
    )
    return [OpportunitySummaryResponse.model_validate(row) for row in rows]


@router.get("/opportunities/{job_id}")
async def get_opportunity_detail(
    job_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> OpportunitySummaryResponse:
    row = await get_opportunity(
        session,
        workspace_id=ctx.workspace_id,
        job_id=uuid.UUID(job_id),
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found")
    return OpportunitySummaryResponse.model_validate(row)


@router.post("/opportunities/paste", dependencies=[Depends(verify_csrf)])
async def paste_opportunity(
    body: PasteOpportunityRequest,
    ctx: TenantContext,
    session: DbSession,
) -> PasteOpportunityResponse:
    try:
        job = await ingest_job_manual(
            session,
            workspace_id=ctx.workspace_id,
            title=body.title,
            description_text=body.description_text,
            apply_url=body.apply_url,
            company_name=body.company_name,
            page_url=body.page_url,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    return PasteOpportunityResponse(
        job_id=str(job.id),
        title=job.title,
        company_name=job.company_name,
    )
