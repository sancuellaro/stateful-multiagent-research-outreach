"""Human approval queue reads (tenant-scoped)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.agents.approval.schemas import OutreachArtifact
from multiagent_os.agents.approval.service import _STATUS_PENDING, ARTIFACT_TYPE_OUTREACH
from multiagent_os.agents.outreach.lint import channel_max_chars
from multiagent_os.agents.outreach.schemas import OutreachChannel
from multiagent_os.applications import service as application_service
from multiagent_os.db.models import AgentRun, Approval, AuditLog, CvVersion, OutreachDraft

_KIND_OUTREACH = "outreach_draft"
_KIND_CV = "tailored_cv"


def _queue_id_approval(approval_id: uuid.UUID) -> str:
    return str(approval_id)


def _queue_id_cv(version_id: uuid.UUID) -> str:
    return f"cv:{version_id}"


async def list_queue(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    rows = (
        await session.execute(
            select(Approval, AgentRun)
            .join(
                AgentRun,
                (AgentRun.workspace_id == Approval.workspace_id)
                & (AgentRun.id == Approval.agent_run_id),
            )
            .where(
                Approval.workspace_id == workspace_id,
                Approval.status == _STATUS_PENDING,
            )
            .order_by(Approval.created_at.desc()),
        )
    ).all()
    for approval, run in rows:
        artifact = OutreachArtifact.model_validate(approval.artifact_json or {})
        items.append(
            {
                "queue_id": _queue_id_approval(approval.id),
                "kind": _KIND_OUTREACH,
                "approval_id": str(approval.id),
                "run_id": str(run.id),
                "title": artifact.subject or artifact.body[:72] or "Outreach draft",
                "preview": artifact.body[:160],
                "channel": artifact.channel,
                "status": approval.status,
                "run_status": run.status,
                "updated_at": approval.updated_at,
            },
        )

    cv_rows = (
        await session.execute(
            select(CvVersion, AgentRun)
            .join(
                AgentRun,
                (AgentRun.workspace_id == CvVersion.workspace_id)
                & (AgentRun.id == CvVersion.agent_run_id),
            )
            .where(
                CvVersion.workspace_id == workspace_id,
                CvVersion.status == "draft",
                CvVersion.agent_run_id.isnot(None),
                AgentRun.status == "waiting_approval",
            )
            .order_by(CvVersion.updated_at.desc()),
        )
    ).all()
    for version, run in cv_rows:
        doc = version.document_json or {}
        header = doc.get("header") or {}
        name = header.get("full_name") or version.label
        items.append(
            {
                "queue_id": _queue_id_cv(version.id),
                "kind": _KIND_CV,
                "cv_version_id": str(version.id),
                "run_id": str(run.id),
                "job_id": str(version.job_id) if version.job_id else None,
                "title": f"Tailored CV — {name}",
                "preview": version.change_reason or "Awaiting document approval",
                "channel": None,
                "status": version.status,
                "run_status": run.status,
                "updated_at": version.updated_at,
            },
        )

    items.sort(key=lambda row: row["updated_at"], reverse=True)
    return items


async def get_outreach_queue_detail(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    approval_id: uuid.UUID,
) -> dict[str, Any] | None:
    row = await session.scalar(
        select(Approval).where(
            Approval.workspace_id == workspace_id,
            Approval.id == approval_id,
        ),
    )
    if row is None:
        return None
    run = await session.scalar(
        select(AgentRun).where(
            AgentRun.workspace_id == workspace_id,
            AgentRun.id == row.agent_run_id,
        ),
    )
    artifact_json = dict(row.artifact_json or {})
    artifact = OutreachArtifact.model_validate(artifact_json)
    original_body = str(artifact_json.get("original_body") or artifact.body)
    draft = await session.scalar(
        select(OutreachDraft)
        .where(
            OutreachDraft.workspace_id == workspace_id,
            OutreachDraft.agent_run_id == row.agent_run_id,
        )
        .order_by(OutreachDraft.created_at.desc())
        .limit(1),
    )
    claims = list(draft.claims or []) if draft else []
    if not original_body and draft:
        original_body = draft.body

    raw_channel = artifact.channel
    if raw_channel == "linkedin_note":
        channel: OutreachChannel | None = "linkedin_note"
    elif raw_channel == "dm":
        channel = "dm"
    elif raw_channel == "email":
        channel = "email"
    else:
        channel = None
    max_chars = channel_max_chars(channel) if channel is not None else None
    body_len = len(artifact.body)

    verifier_warnings: list[str] = []
    lint_warnings: list[str] = []
    if draft and draft.rationale:
        lint_warnings.append(draft.rationale[:500])

    sent_record = await _latest_sent_audit(
        session, workspace_id=workspace_id, approval_id=approval_id
    )

    return {
        "queue_id": _queue_id_approval(row.id),
        "kind": _KIND_OUTREACH,
        "approval_id": str(row.id),
        "run_id": str(row.agent_run_id),
        "artifact_type": ARTIFACT_TYPE_OUTREACH,
        "status": row.status,
        "run_status": run.status if run else None,
        "artifact_version": row.artifact_version,
        "content_sha256": row.content_sha256,
        "channel": artifact.channel,
        "language": artifact.language,
        "subject": artifact.subject,
        "original_body": original_body,
        "draft_body": artifact.body,
        "claims": claims,
        "lint_warnings": lint_warnings,
        "verifier_warnings": verifier_warnings,
        "character_limit": max_chars,
        "character_count": body_len,
        "manual_sent_at": sent_record.get("sent_at") if sent_record else None,
        "follow_up_due_at": sent_record.get("follow_up_due_at") if sent_record else None,
    }


async def get_cv_queue_detail(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    version_id: uuid.UUID,
) -> dict[str, Any] | None:
    version = await session.scalar(
        select(CvVersion).where(
            CvVersion.workspace_id == workspace_id,
            CvVersion.id == version_id,
        ),
    )
    if version is None:
        return None
    report = version.verifier_report_json or {}
    warnings = [
        f"{row.get('claim_id')}: {row.get('status')}"
        for row in report.get("claim_results", [])
        if row.get("status") in ("blocked", "unverified")
    ]
    doc = version.document_json or {}
    claims = doc.get("claims") or []
    return {
        "queue_id": _queue_id_cv(version.id),
        "kind": _KIND_CV,
        "cv_version_id": str(version.id),
        "job_id": str(version.job_id) if version.job_id else None,
        "run_id": str(version.agent_run_id) if version.agent_run_id else None,
        "title": version.label,
        "original_body": version.change_reason or "Imported base CV",
        "draft_body": _cv_plaintext(doc),
        "claims": claims,
        "lint_warnings": [],
        "verifier_warnings": warnings,
        "character_limit": None,
        "character_count": len(_cv_plaintext(doc)),
        "status": version.status,
        "content_sha256": version.pdf_sha256,
        "artifact_version": 1,
    }


def _cv_plaintext(document: dict[str, Any]) -> str:
    claims = document.get("claims") or []
    lines = [str(c.get("text") or "") for c in claims if isinstance(c, dict)]
    return "\n".join(line for line in lines if line.strip()) or "(Document claims)"


async def _latest_sent_audit(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    approval_id: uuid.UUID,
) -> dict[str, Any] | None:
    rows = (
        await session.scalars(
            select(AuditLog)
            .where(
                AuditLog.workspace_id == workspace_id,
                AuditLog.action == "approval.marked_sent",
            )
            .order_by(AuditLog.created_at.desc())
            .limit(50),
        )
    ).all()
    aid = str(approval_id)
    for row in rows:
        meta = dict(row.metadata_json or {})
        if meta.get("approval_id") == aid:
            return meta
    return None


async def record_manual_send(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    approval_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    follow_up_days: int = 7,
) -> dict[str, Any]:
    approval = await session.scalar(
        select(Approval).where(
            Approval.workspace_id == workspace_id,
            Approval.id == approval_id,
        ),
    )
    if approval is None:
        raise ValueError("Approval not found")
    if approval.status not in ("approved", "edited"):
        raise ValueError("Approval must be approved before marking sent")

    run = await session.scalar(
        select(AgentRun).where(
            AgentRun.workspace_id == workspace_id,
            AgentRun.id == approval.agent_run_id,
        ),
    )
    sent_at = datetime.now(UTC)
    follow_due = sent_at + timedelta(days=max(1, min(follow_up_days, 90)))

    job_id_raw = (run.input_json or {}).get("job_id") if run else None
    if job_id_raw:
        from multiagent_os.db.models import Application

        app = await session.scalar(
            select(Application).where(
                Application.workspace_id == workspace_id,
                Application.job_id == uuid.UUID(str(job_id_raw)),
            ),
        )
        if app is not None:
            follow_ups = list(app.follow_ups or [])
            follow_ups.append(
                {
                    "id": str(uuid.uuid4()),
                    "action": "Follow up after manual outreach send",
                    "due_at": follow_due.isoformat(),
                    "completed_at": None,
                },
            )
            await application_service.update_metadata(
                session,
                workspace_id=workspace_id,
                application_id=app.id,
                user_id=actor_user_id,
                contacts=None,
                next_action="Follow up on outreach",
                due_at=follow_due,
                follow_ups=follow_ups,
                expected_version=app.version,
            )

    meta = {
        "approval_id": str(approval_id),
        "sent_at": sent_at.isoformat(),
        "follow_up_due_at": follow_due.isoformat(),
        "actor_user_id": str(actor_user_id),
    }
    session.add(
        AuditLog(
            workspace_id=workspace_id,
            action="approval.marked_sent",
            metadata_json=meta,
            created_at=sent_at,
        ),
    )
    return meta
