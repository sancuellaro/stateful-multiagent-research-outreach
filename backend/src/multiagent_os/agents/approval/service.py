"""Approval persistence + audit (transactional)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.agents.approval.content_hash import content_sha256
from multiagent_os.agents.approval.schemas import (
    ApprovalDecision,
    OutreachArtifact,
    SubmitDecisionResult,
)
from multiagent_os.agents.outreach.lint import lint_draft
from multiagent_os.agents.outreach.schemas import (
    OutreachChannel,
    OutreachClaim,
    OutreachDraftPayload,
    OutreachLanguage,
)
from multiagent_os.core.exceptions import ConflictError, CrossTenantAccessError, ForbiddenError
from multiagent_os.db.models import AgentRun, Approval, AuditLog

ARTIFACT_TYPE_OUTREACH = "outreach_draft"
_STATUS_PENDING = "pending"
_STATUS_APPROVED = "approved"
_STATUS_EDITED = "edited"
_STATUS_REJECTED = "rejected"


def _audit(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    action: str,
    metadata: dict[str, Any],
) -> None:
    session.add(
        AuditLog(
            workspace_id=workspace_id,
            action=action,
            metadata_json=metadata,
            created_at=datetime.now(UTC),
        ),
    )


async def ensure_pending_approval(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    owner_user_id: uuid.UUID,
    artifact: OutreachArtifact,
    artifact_version: int,
    idempotency_key: str,
) -> Approval:
    existing = await session.scalar(
        select(Approval).where(
            Approval.workspace_id == workspace_id,
            Approval.idempotency_key == idempotency_key,
        ),
    )
    sha = content_sha256(artifact=artifact.model_dump(mode="json"), version=artifact_version)
    if existing is not None:
        return existing
    artifact_payload = artifact.model_dump(mode="json")
    artifact_payload.setdefault("original_body", artifact.body)
    row = Approval(
        workspace_id=workspace_id,
        agent_run_id=run_id,
        owner_user_id=owner_user_id,
        subject_type=ARTIFACT_TYPE_OUTREACH,
        subject_id=run_id,
        artifact_type=ARTIFACT_TYPE_OUTREACH,
        artifact_version=artifact_version,
        content_sha256=sha,
        artifact_json=artifact_payload,
        status=_STATUS_PENDING,
        idempotency_key=idempotency_key,
    )
    session.add(row)
    await session.flush()
    return row


async def submit_approval_decision(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run: AgentRun,
    approval_id: uuid.UUID,
    decider_user_id: uuid.UUID,
    decision: ApprovalDecision,
    company_brief: dict[str, Any],
    verified_evidence_ids: list[str],
    decision_idempotency_key: str,
) -> SubmitDecisionResult:
    if run.user_id != decider_user_id:
        raise ForbiddenError("Only the run owner may approve this artifact")

    approval = await session.scalar(
        select(Approval).where(
            Approval.workspace_id == workspace_id,
            Approval.id == approval_id,
            Approval.agent_run_id == run.id,
        ),
    )
    if approval is None:
        raise CrossTenantAccessError("Approval not found")

    if approval.status != _STATUS_PENDING:
        if approval.decision_idempotency_key == decision_idempotency_key:
            return SubmitDecisionResult(
                approval_id=str(approval.id),
                status=approval.status,
                artifact_version=approval.artifact_version,
                content_sha256=approval.content_sha256 or "",
                idempotent_replay=True,
            )
        raise ConflictError("Approval already decided")

    if decision.artifact_version != approval.artifact_version:
        raise ConflictError("Artifact version mismatch")
    if decision.content_sha256 != approval.content_sha256:
        raise ConflictError("content_sha256 does not match current artifact")

    artifact = OutreachArtifact.model_validate(approval.artifact_json or {})
    lint_errors: list[str] = []
    final_status = _STATUS_APPROVED

    if decision.action == "reject":
        approval.status = _STATUS_REJECTED
        approval.decided_by = decider_user_id
        approval.decided_at = datetime.now(UTC)
        approval.comment = decision.comment
        approval.reject_reason = decision.reject_reason
        approval.decision_idempotency_key = decision_idempotency_key
        approval.resume_payload_json = decision.model_dump(mode="json")
        _audit(
            session,
            workspace_id=workspace_id,
            action="approval.rejected",
            metadata={
                "approval_id": str(approval.id),
                "run_id": str(run.id),
                "reason": decision.reject_reason,
            },
        )
        return SubmitDecisionResult(
            approval_id=str(approval.id),
            status=approval.status,
            artifact_version=approval.artifact_version,
            content_sha256=approval.content_sha256,
        )

    if decision.action == "edit":
        artifact.body = (decision.new_content or "").strip()
        claims = [
            OutreachClaim(text=artifact.body[:120], company_source_url="https://placeholder.local"),
        ]
        if verified_evidence_ids:
            claims.append(
                OutreachClaim(
                    text="Verified evidence",
                    evidence_id=uuid.UUID(verified_evidence_ids[0]),
                ),
            )
        payload = OutreachDraftPayload(
            subject=artifact.subject,
            body=artifact.body,
            claims=claims,
            rationale="Human-edited draft",
        )
        from multiagent_os.research.schemas import CompanyBrief

        brief = CompanyBrief.model_validate(company_brief)
        urls = set(brief.source_urls)
        if brief.product and brief.product.source_url:
            urls.add(brief.product.source_url)
        verified = {uuid.UUID(v) for v in verified_evidence_ids}
        raw_channel = artifact.channel
        if raw_channel == "linkedin_note":
            channel: OutreachChannel = "linkedin_note"
        elif raw_channel == "dm":
            channel = "dm"
        else:
            channel = "email"
        language: OutreachLanguage = "es" if artifact.language == "es" else "en"
        from multiagent_os.cv.evidence_load import load_verified_evidence_catalog

        catalog = await load_verified_evidence_catalog(session, workspace_id=workspace_id)
        cleaned, lint_errors = lint_draft(
            payload,
            channel=channel,
            language=language,
            verified_evidence=verified,
            company_urls=urls,
            prior_bodies=[],
            evidence_catalog=catalog,
            workspace_id=workspace_id,
        )
        if cleaned is None:
            approval.status = _STATUS_PENDING
            approval.comment = "; ".join(lint_errors)
            await session.flush()
            return SubmitDecisionResult(
                approval_id=str(approval.id),
                status=approval.status,
                artifact_version=approval.artifact_version,
                content_sha256=approval.content_sha256,
                lint_errors=lint_errors,
            )
        artifact.body = cleaned.body
        approval.artifact_version += 1
        approval.content_sha256 = content_sha256(
            artifact=artifact.model_dump(mode="json"),
            version=approval.artifact_version,
        )
        approval.artifact_json = artifact.model_dump(mode="json")
        final_status = _STATUS_EDITED
        decision = decision.model_copy(
            update={
                "artifact_version": approval.artifact_version,
                "content_sha256": approval.content_sha256,
                "new_content": artifact.body,
            },
        )

    approval.status = final_status
    approval.decided_by = decider_user_id
    approval.decided_at = datetime.now(UTC)
    approval.comment = decision.comment
    approval.decision_idempotency_key = decision_idempotency_key
    approval.resume_payload_json = decision.model_dump(mode="json")
    _audit(
        session,
        workspace_id=workspace_id,
        action=f"approval.{final_status}",
        metadata={
            "approval_id": str(approval.id),
            "run_id": str(run.id),
            "artifact_version": approval.artifact_version,
            "content_sha256": approval.content_sha256,
        },
    )
    return SubmitDecisionResult(
        approval_id=str(approval.id),
        status=approval.status,
        artifact_version=approval.artifact_version,
        content_sha256=approval.content_sha256 or "",
    )


async def get_approval_for_run(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    approval_id: uuid.UUID,
) -> Approval:
    row = await session.scalar(
        select(Approval).where(
            Approval.workspace_id == workspace_id,
            Approval.id == approval_id,
            Approval.agent_run_id == run_id,
        ),
    )
    if row is None:
        raise CrossTenantAccessError("Approval not found")
    return row


async def latest_resume_payload_for_run(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> dict[str, Any] | None:
    row = await session.scalar(
        select(Approval)
        .where(
            Approval.workspace_id == workspace_id,
            Approval.agent_run_id == run_id,
            Approval.resume_payload_json.isnot(None),
        )
        .order_by(Approval.decided_at.desc().nullslast())
        .limit(1),
    )
    if row is None:
        return None
    return dict(row.resume_payload_json or {})


async def clear_resume_payload_for_run(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> None:
    rows = (
        await session.scalars(
            select(Approval).where(
                Approval.workspace_id == workspace_id,
                Approval.agent_run_id == run_id,
                Approval.resume_payload_json.isnot(None),
            ),
        )
    ).all()
    for row in rows:
        row.resume_payload_json = None
