"""Human approval queue and decisions."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status

from multiagent_os.agents.approval.queue import (
    get_cv_queue_detail,
    get_outreach_queue_detail,
    list_queue,
    record_manual_send,
)
from multiagent_os.agents.run_control import resume_run_with_decision
from multiagent_os.api.schemas.approvals import SubmitApprovalRequest, SubmitApprovalResponse
from multiagent_os.api.schemas.approvals_queue import (
    MarkManualSendRequest,
    MarkManualSendResponse,
    QueueItemDetail,
    QueueItemSummary,
)
from multiagent_os.api.schemas.runs import ResumeRunRequest, ResumeRunResponse
from multiagent_os.auth.dependencies import DbSession, TenantContext, verify_csrf

router = APIRouter(tags=["approvals"])


@router.get("/approvals/queue")
async def approval_queue(
    ctx: TenantContext,
    session: DbSession,
) -> list[QueueItemSummary]:
    rows = await list_queue(session, workspace_id=ctx.workspace_id)
    return [QueueItemSummary.model_validate(row) for row in rows]


@router.get("/approvals/queue/{queue_id}")
async def approval_queue_detail(
    queue_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> QueueItemDetail:
    if queue_id.startswith("cv:"):
        vid = uuid.UUID(queue_id.removeprefix("cv:"))
        row = await get_cv_queue_detail(session, workspace_id=ctx.workspace_id, version_id=vid)
    else:
        row = await get_outreach_queue_detail(
            session,
            workspace_id=ctx.workspace_id,
            approval_id=uuid.UUID(queue_id),
        )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Queue item not found")
    return QueueItemDetail.model_validate(row)


@router.post(
    "/approvals/{approval_id}/mark-sent",
    dependencies=[Depends(verify_csrf)],
)
async def mark_manual_sent(
    approval_id: str,
    body: MarkManualSendRequest,
    ctx: TenantContext,
    session: DbSession,
) -> MarkManualSendResponse:
    try:
        meta = await record_manual_send(
            session,
            workspace_id=ctx.workspace_id,
            approval_id=uuid.UUID(approval_id),
            actor_user_id=ctx.user.id,
            follow_up_days=body.follow_up_days,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    return MarkManualSendResponse(
        sent_at=str(meta["sent_at"]),
        follow_up_due_at=str(meta["follow_up_due_at"]),
    )


def _to_resume(body: SubmitApprovalRequest, approval_id: str) -> ResumeRunRequest:
    return ResumeRunRequest(
        approval_id=approval_id,
        action=body.action,
        content_sha256=body.content_sha256,
        artifact_version=body.artifact_version,
        comment=body.comment,
        new_content=body.new_content,
        reject_reason=body.reject_reason,
        decision_idempotency_key=body.decision_idempotency_key,
    )


def _from_resume(result: ResumeRunResponse) -> SubmitApprovalResponse:
    return SubmitApprovalResponse(
        approval_id=result.approval_id,
        status=result.status,
        artifact_version=result.artifact_version,
        content_sha256=result.content_sha256,
        idempotent_replay=result.idempotent_replay,
        lint_errors=result.lint_errors,
        run_status=result.run_status,
    )


@router.post(
    "/runs/{run_id}/approvals/{approval_id}/decision",
    dependencies=[Depends(verify_csrf)],
)
async def submit_approval_decision_route(
    run_id: str,
    approval_id: str,
    body: SubmitApprovalRequest,
    ctx: TenantContext,
    session: DbSession,
) -> SubmitApprovalResponse:
    result = await resume_run_with_decision(
        session,
        workspace_id=ctx.workspace_id,
        run_id=uuid.UUID(run_id),
        actor_user_id=ctx.user.id,
        body=_to_resume(body, approval_id),
    )
    return _from_resume(result)
