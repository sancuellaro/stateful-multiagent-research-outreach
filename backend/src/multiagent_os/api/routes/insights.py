"""Opportunity matching insights (workspace-scoped aggregates)."""

from __future__ import annotations

from fastapi import APIRouter

from multiagent_os.api.schemas.insights import (
    OpportunityMatchingInsightsResponse,
    PracticeOverviewResponse,
)
from multiagent_os.auth.dependencies import DbSession, TenantContext
from multiagent_os.opportunities.insights import build_opportunity_matching_insights
from multiagent_os.practice.overview import build_practice_overview

router = APIRouter(tags=["insights"])


@router.get("/insights/opportunity-matching")
async def opportunity_matching_insights(
    ctx: TenantContext,
    session: DbSession,
) -> OpportunityMatchingInsightsResponse:
    payload = await build_opportunity_matching_insights(session, workspace_id=ctx.workspace_id)
    return OpportunityMatchingInsightsResponse.model_validate(payload)


@router.get("/practice/overview")
async def practice_overview(
    ctx: TenantContext,
    session: DbSession,
) -> PracticeOverviewResponse:
    payload = await build_practice_overview(session, workspace_id=ctx.workspace_id)
    return PracticeOverviewResponse.model_validate(payload)
