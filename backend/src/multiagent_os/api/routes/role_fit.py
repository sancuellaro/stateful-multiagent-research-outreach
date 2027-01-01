"""Role-fit API (parse JD, match evidence, score, plan)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from multiagent_os.api.schemas.role_fit import (
    GapPlanActionResponse,
    RoleFitMatrixRowResponse,
    RoleFitPlanResponse,
    RoleFitRequest,
    RoleFitResponse,
)
from multiagent_os.auth.dependencies import DbSession, TenantContext, verify_csrf
from multiagent_os.knowledge.jd_validation import InvalidJobDescriptionError
from multiagent_os.knowledge.role_adaptation import analyze_role_fit

router = APIRouter(tags=["role-fit"])


@router.post("/role-fit", dependencies=[Depends(verify_csrf)])
async def role_fit(
    body: RoleFitRequest,
    ctx: TenantContext,
    session: DbSession,
) -> RoleFitResponse:
    try:
        result = await analyze_role_fit(
            session,
            workspace_id=ctx.workspace_id,
            jd_text=body.jd_text,
            user_id=ctx.user.id,
        )
    except InvalidJobDescriptionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    return RoleFitResponse(
        title=result.requirements.title,
        fit_score=result.fit_score,
        matrix=[
            RoleFitMatrixRowResponse(
                requirement=row.requirement,
                category=row.category,
                status=row.status,
                evidence_ids=[str(eid) for eid in row.evidence_ids],
                rationale=row.rationale,
            )
            for row in result.matrix
        ],
        plan=RoleFitPlanResponse(
            hard_blocker_notes=result.plan.hard_blocker_notes,
            framing_advice=result.plan.framing_advice,
            gap_plan=[
                GapPlanActionResponse(
                    requirement=item.requirement,
                    action=item.action,
                    notes=item.notes,
                )
                for item in result.plan.gap_plan
            ],
        ),
    )
