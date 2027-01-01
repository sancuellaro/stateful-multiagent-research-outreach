"""Immutable CV version persistence (insert-only)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.applications.constants import ACTOR_USER
from multiagent_os.core.exceptions import ConflictError, CrossTenantAccessError
from multiagent_os.cv.schema import CVDocument
from multiagent_os.cv.versions.diff import CvStructuralDiff, compute_structural_diff
from multiagent_os.db.models import Application, ApplicationEvent, CvVersion

_STATUS_DRAFT = "draft"
_STATUS_APPROVED = "approved"


async def get_version(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    version_id: uuid.UUID,
) -> CvVersion:
    row = await session.scalar(
        select(CvVersion).where(
            CvVersion.workspace_id == workspace_id,
            CvVersion.id == version_id,
        ),
    )
    if row is None:
        raise CrossTenantAccessError("CV version not found")
    return row


async def insert_version(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    job_id: uuid.UUID,
    document: CVDocument,
    parent_version_id: uuid.UUID | None = None,
    status: str = _STATUS_DRAFT,
    verifier_report: dict[str, Any] | None = None,
    prompt_versions: dict[str, str] | None = None,
    model_versions: dict[str, str] | None = None,
    approval_id: uuid.UUID | None = None,
    pdf_sha256: str | None = None,
    change_reason: str | None = None,
    agent_run_id: uuid.UUID | None = None,
    label: str = "",
) -> CvVersion:
    if parent_version_id is not None:
        parent = await get_version(session, workspace_id=workspace_id, version_id=parent_version_id)
        if parent.job_id and parent.job_id != job_id:
            raise ConflictError("job_id must match parent CV version job")

    row = CvVersion(
        workspace_id=workspace_id,
        label=label or f"job:{job_id}",
        parent_version_id=parent_version_id,
        job_id=job_id,
        status=status,
        document_json=document.model_dump(mode="json"),
        verifier_report_json=verifier_report,
        prompt_versions_json=dict(prompt_versions or {}),
        model_versions_json=dict(model_versions or {}),
        approval_id=approval_id,
        pdf_sha256=pdf_sha256,
        change_reason=change_reason,
        agent_run_id=agent_run_id,
    )
    session.add(row)
    await session.flush()
    return row


async def create_edit_version(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    parent_version_id: uuid.UUID,
    document: CVDocument,
    change_reason: str,
    verifier_report: dict[str, Any] | None = None,
    prompt_versions: dict[str, str] | None = None,
    model_versions: dict[str, str] | None = None,
    agent_run_id: uuid.UUID | None = None,
) -> CvVersion:
    parent = await get_version(session, workspace_id=workspace_id, version_id=parent_version_id)
    if parent.job_id is None:
        raise ConflictError("parent version missing job_id")
    return await insert_version(
        session,
        workspace_id=workspace_id,
        job_id=parent.job_id,
        document=document,
        parent_version_id=parent_version_id,
        status=_STATUS_DRAFT,
        verifier_report=verifier_report,
        prompt_versions=prompt_versions,
        model_versions=model_versions,
        change_reason=change_reason,
        agent_run_id=agent_run_id,
    )


async def create_approved_version(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    parent_version_id: uuid.UUID,
    approval_id: uuid.UUID,
    pdf_sha256: str,
    verifier_report: dict[str, Any] | None = None,
) -> CvVersion:
    parent = await get_version(session, workspace_id=workspace_id, version_id=parent_version_id)
    if parent.status == _STATUS_APPROVED:
        raise ConflictError("approved versions cannot be mutated; insert a new snapshot")
    if parent.job_id is None:
        raise ConflictError("parent version missing job_id")
    doc = CVDocument.model_validate(parent.document_json)
    return await insert_version(
        session,
        workspace_id=workspace_id,
        job_id=parent.job_id,
        document=doc,
        parent_version_id=parent_version_id,
        status=_STATUS_APPROVED,
        verifier_report=verifier_report or parent.verifier_report_json,
        prompt_versions=dict(parent.prompt_versions_json or {}),
        model_versions=dict(parent.model_versions_json or {}),
        approval_id=approval_id,
        pdf_sha256=pdf_sha256,
        change_reason="human_approval",
        agent_run_id=parent.agent_run_id,
        label=parent.label,
    )


async def link_approved_version_to_application(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    application_id: uuid.UUID,
    cv_version_id: uuid.UUID,
) -> Application:
    version = await get_version(session, workspace_id=workspace_id, version_id=cv_version_id)
    if version.status != _STATUS_APPROVED:
        raise ConflictError("only approved CV versions may be linked to applications")
    app = await session.scalar(
        select(Application).where(
            Application.workspace_id == workspace_id,
            Application.id == application_id,
        ),
    )
    if app is None:
        raise CrossTenantAccessError("Application not found")
    if version.job_id != app.job_id:
        raise ConflictError("CV version job_id does not match application job")
    app.approved_cv_version_id = cv_version_id
    session.add(
        ApplicationEvent(
            workspace_id=workspace_id,
            application_id=application_id,
            event_type="cv_version_linked",
            actor_type=ACTOR_USER,
            note=f"approved_cv_version_id={cv_version_id}",
        ),
    )
    await session.flush()
    return app


async def diff_versions(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    head_version_id: uuid.UUID,
    base_version_id: uuid.UUID,
) -> CvStructuralDiff:
    head = await get_version(session, workspace_id=workspace_id, version_id=head_version_id)
    base = await get_version(session, workspace_id=workspace_id, version_id=base_version_id)
    head_doc = CVDocument.model_validate(head.document_json)
    base_doc = CVDocument.model_validate(base.document_json)
    job_id = str(head.job_id) if head.job_id else None
    if base.job_id and head.job_id and base.job_id != head.job_id:
        raise ConflictError("cannot diff versions from different jobs")
    return compute_structural_diff(
        base_doc=base_doc,
        head_doc=head_doc,
        base_version_id=str(base_version_id),
        head_version_id=str(head_version_id),
        job_id=job_id,
    )
