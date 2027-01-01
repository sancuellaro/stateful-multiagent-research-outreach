"""Human-in-the-loop approval node (interrupt only — no LLM)."""

from __future__ import annotations

import uuid
from typing import Any, Protocol, cast

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from multiagent_os.agents.approval.content_hash import content_sha256
from multiagent_os.agents.approval.schemas import ApprovalDecision, OutreachArtifact
from multiagent_os.agents.approval.service import ARTIFACT_TYPE_OUTREACH, ensure_pending_approval
from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.policies import idempotency_key, merge_idempotent
from multiagent_os.agents.progress import emit_run_progress
from multiagent_os.agents.state import ResearchRunState
from multiagent_os.db.session import tenant_session


class ApprovalBootstrap(Protocol):
    async def __call__(
        self,
        *,
        workspace_id: uuid.UUID,
        run_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        artifact: OutreachArtifact,
        artifact_version: int,
        idempotency_key: str,
    ) -> tuple[uuid.UUID, str]: ...


def _artifact_from_state(state: ResearchRunState) -> tuple[OutreachArtifact, int]:
    raw = dict(state.get("outreach_approval_artifact") or {})
    version = int(state.get("outreach_approval_version") or 1)
    artifact = OutreachArtifact(
        channel=str(raw.get("channel") or state.get("outreach_channel") or "linkedin_note"),
        language=str(raw.get("language") or state.get("outreach_language") or "en"),
        subject=raw.get("subject"),
        body=str(raw.get("body") or "Pending outreach draft"),
        recipient_type=str(
            raw.get("recipient_type") or state.get("outreach_recipient_type") or "recruiter"
        ),
    )
    return artifact, version


async def _bootstrap_approval(
    ctx: ResearchRunContext,
    *,
    artifact: OutreachArtifact,
    artifact_version: int,
    ensure_key: str,
) -> tuple[uuid.UUID, str]:
    custom: ApprovalBootstrap | None = ctx.approval_bootstrap
    if custom is not None:
        return await custom(
            workspace_id=ctx.workspace_id,
            run_id=ctx.run_id,
            owner_user_id=ctx.user_id,
            artifact=artifact,
            artifact_version=artifact_version,
            idempotency_key=ensure_key,
        )
    async with tenant_session(ctx.workspace_id) as session:
        row = await ensure_pending_approval(
            session,
            workspace_id=ctx.workspace_id,
            run_id=ctx.run_id,
            owner_user_id=ctx.user_id,
            artifact=artifact,
            artifact_version=artifact_version,
            idempotency_key=ensure_key,
        )
    return row.id, row.content_sha256 or ""


def _preview(body: str, *, limit: int = 400) -> str:
    text = body.strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


async def human_approval(
    state: ResearchRunState,
    runtime: Runtime[ResearchRunContext],
) -> ResearchRunState:
    if state.get("approval_complete"):
        return {}

    ctx = runtime.context
    emit_run_progress(phase="approval", status="awaiting_decision", node="human_approval")
    artifact, artifact_version = _artifact_from_state(state)
    sha = content_sha256(artifact=artifact.model_dump(mode="json"), version=artifact_version)
    ensure_key = idempotency_key(ctx.run_id, "human_approval", "ensure", artifact_version)
    existing_keys = set(state.get("idempotency_keys") or [])
    approval_id: uuid.UUID | None = None
    if ensure_key not in existing_keys:
        approval_id, stored_sha = await _bootstrap_approval(
            ctx,
            artifact=artifact,
            artifact_version=artifact_version,
            ensure_key=ensure_key,
        )
        if stored_sha and stored_sha != sha:
            sha = stored_sha
    else:
        aid = state.get("approval_id")
        if aid:
            approval_id = uuid.UUID(str(aid))

    if approval_id is None:
        approval_id = uuid.UUID(str(state.get("approval_id") or ctx.run_id))

    payload: dict[str, Any] = {
        "approval_id": str(approval_id),
        "artifact_type": ARTIFACT_TYPE_OUTREACH,
        "artifact_version": artifact_version,
        "content_sha256": sha,
        "preview": _preview(artifact.body),
    }

    decision_raw = interrupt(payload, response_schema=ApprovalDecision)
    decision = (
        decision_raw
        if isinstance(decision_raw, ApprovalDecision)
        else ApprovalDecision.model_validate(decision_raw)
    )

    patch: ResearchRunState = {
        "approval_id": str(approval_id),
        "approval_content_sha256": sha,
        "approval_artifact_version": artifact_version,
    }

    if decision.action == "reject":
        patch.update(
            {
                "approval_complete": True,
                "export_unlocked": False,
                "run_status": "failed",
                "run_failure_code": "approval_rejected",
            },
        )
    else:
        artifact_patch: dict[str, Any] = artifact.model_dump(mode="json")
        if decision.action == "edit" and decision.new_content:
            artifact_patch["body"] = decision.new_content.strip()
        patch.update(
            {
                "approval_complete": True,
                "export_unlocked": True,
                "run_status": "completed",
                "run_failure_code": None,
                "outreach_approval_artifact": artifact_patch,
                "outreach_approval_version": decision.artifact_version,
                "approval_artifact_version": decision.artifact_version,
                "approval_content_sha256": decision.content_sha256,
            },
        )

    if ensure_key not in existing_keys:
        return cast(ResearchRunState, merge_idempotent(state, key=ensure_key, patch=patch))
    return patch
