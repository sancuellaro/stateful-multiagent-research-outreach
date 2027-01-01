"""Shared run resume (approval decision) orchestration."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.agents.approval.schemas import ApprovalDecision
from multiagent_os.agents.approval.service import (
    get_approval_for_run,
    submit_approval_decision,
)
from multiagent_os.agents.run_service import (
    WAITING_APPROVAL_STATUS,
    enqueue_run_resume,
    get_run_for_workspace,
)
from multiagent_os.api.schemas.runs import ResumeRunRequest, ResumeRunResponse
from multiagent_os.core.exceptions import ConflictError


async def resume_run_with_decision(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    body: ResumeRunRequest,
) -> ResumeRunResponse:
    run = await get_run_for_workspace(session, workspace_id=workspace_id, run_id=run_id)
    if run.status != WAITING_APPROVAL_STATUS:
        raise ConflictError("Run is not waiting for approval")

    decision = ApprovalDecision(
        action=body.action,
        content_sha256=body.content_sha256,
        artifact_version=body.artifact_version,
        comment=body.comment,
        new_content=body.new_content,
        reject_reason=body.reject_reason,
    )
    await get_approval_for_run(
        session,
        workspace_id=workspace_id,
        run_id=run.id,
        approval_id=uuid.UUID(body.approval_id),
    )
    input_json = run.input_json or {}
    strategy = input_json.get("role_fit_strategy") or {}
    result = await submit_approval_decision(
        session,
        workspace_id=workspace_id,
        run=run,
        approval_id=uuid.UUID(body.approval_id),
        decider_user_id=actor_user_id,
        decision=decision,
        company_brief=dict(input_json.get("company_brief") or {}),
        verified_evidence_ids=[str(x) for x in (strategy.get("top_strengths") or [])],
        decision_idempotency_key=body.decision_idempotency_key,
    )
    run_status: str | None = None
    if result.lint_errors:
        run_status = WAITING_APPROVAL_STATUS
    elif not result.idempotent_replay:
        await enqueue_run_resume(
            session,
            workspace_id=workspace_id,
            run_id=run.id,
            decision_idempotency_key=body.decision_idempotency_key,
        )
        run_status = "pending"
    return ResumeRunResponse(
        approval_id=result.approval_id,
        status=result.status,
        artifact_version=result.artifact_version,
        content_sha256=result.content_sha256,
        idempotent_replay=result.idempotent_replay,
        lint_errors=result.lint_errors,
        run_status=run_status,
    )
