"""Document Studio orchestration (server-side verifier + versioning)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.core.exceptions import ConflictError, CrossTenantAccessError, ForbiddenError
from multiagent_os.cv.evidence_load import (
    load_evidence_rows_for_ids,
    load_verified_evidence_catalog,
)
from multiagent_os.cv.render import (
    assert_download_allowed,
    build_render_view,
    render_cv_latex,
    render_cv_pdf,
)
from multiagent_os.cv.schema import CVDocument
from multiagent_os.cv.studio import CvStudioPayload, build_studio_payload
from multiagent_os.cv.verifier import verify_cv_document
from multiagent_os.cv.versions.document_edit import apply_claim_text_edit
from multiagent_os.cv.versions.hash import cv_document_sha256
from multiagent_os.cv.versions.service import (
    create_approved_version,
    create_edit_version,
    get_version,
    link_approved_version_to_application,
)
from multiagent_os.db.models import AgentRun, Application, Approval, CvVersion


async def get_latest_cv_version_for_job(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    job_id: uuid.UUID,
) -> CvVersion | None:
    return await session.scalar(
        select(CvVersion)
        .where(
            CvVersion.workspace_id == workspace_id,
            CvVersion.job_id == job_id,
        )
        .order_by(CvVersion.created_at.desc())
        .limit(1),
    )


async def get_application_for_job(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    job_id: uuid.UUID,
) -> Application | None:
    return await session.scalar(
        select(Application)
        .where(
            Application.workspace_id == workspace_id,
            Application.job_id == job_id,
        )
        .limit(1),
    )


def _collect_evidence_ids(doc: CVDocument) -> set[uuid.UUID]:
    from multiagent_os.cv.versions.flatten import flatten_cv_document

    ids: set[uuid.UUID] = set()
    for claim in flatten_cv_document(doc):
        for eid in claim.evidence_ids:
            ids.add(uuid.UUID(eid))
    return ids


async def load_studio_for_version(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    version_id: uuid.UUID,
) -> CvStudioPayload:
    version = await get_version(session, workspace_id=workspace_id, version_id=version_id)
    doc = CVDocument.model_validate(version.document_json)
    eids = _collect_evidence_ids(doc)
    evidence_rows = await load_evidence_rows_for_ids(
        session,
        workspace_id=workspace_id,
        evidence_ids=eids,
    )
    app = None
    if version.job_id:
        app = await get_application_for_job(
            session,
            workspace_id=workspace_id,
            job_id=version.job_id,
        )
    human_approved = version.status == "approved" or (
        app is not None and app.approved_cv_version_id == version.id
    )
    artifact_verified = bool((version.verifier_report_json or {}).get("artifact_verified"))
    export_unlocked = artifact_verified and human_approved
    run_status = await run_status_for_studio(
        session,
        workspace_id=workspace_id,
        run_id=version.agent_run_id,
    )
    return build_studio_payload(
        version,
        application_id=app.id if app else None,
        agent_run_id=version.agent_run_id,
        evidence_rows=evidence_rows,
        export_unlocked=export_unlocked,
        human_approved=human_approved,
        run_status=run_status,
    )


async def load_studio_for_job(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    job_id: uuid.UUID,
) -> CvStudioPayload:
    version = await get_latest_cv_version_for_job(
        session,
        workspace_id=workspace_id,
        job_id=job_id,
    )
    if version is None:
        raise CrossTenantAccessError("No CV version for this opportunity")
    return await load_studio_for_version(
        session,
        workspace_id=workspace_id,
        version_id=version.id,
    )


async def edit_claim_and_reverify(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    parent_version_id: uuid.UUID,
    claim_id: str,
    new_text: str,
    change_reason: str,
) -> CvStudioPayload:
    parent = await get_version(session, workspace_id=workspace_id, version_id=parent_version_id)
    if parent.status == "approved":
        raise ConflictError("cannot edit an approved CV version; edit creates a new draft")
    doc = CVDocument.model_validate(parent.document_json)
    edited = apply_claim_text_edit(doc, claim_id=claim_id, new_text=new_text)
    catalog = await load_verified_evidence_catalog(session, workspace_id=workspace_id)
    report = await verify_cv_document(
        edited,
        catalog=catalog,
        workspace_id=workspace_id,
        judge=None,
    )
    verifier_json = report.model_dump(mode="json")
    new_row = await create_edit_version(
        session,
        workspace_id=workspace_id,
        parent_version_id=parent_version_id,
        document=edited,
        change_reason=change_reason.strip() or "inline_edit",
        verifier_report=verifier_json,
        prompt_versions=dict(parent.prompt_versions_json or {}),
        model_versions=dict(parent.model_versions_json or {}),
        agent_run_id=parent.agent_run_id,
    )
    eids = _collect_evidence_ids(edited)
    evidence_rows = await load_evidence_rows_for_ids(
        session,
        workspace_id=workspace_id,
        evidence_ids=eids,
    )
    app = None
    if new_row.job_id:
        app = await get_application_for_job(
            session,
            workspace_id=workspace_id,
            job_id=new_row.job_id,
        )
    return build_studio_payload(
        new_row,
        application_id=app.id if app else None,
        agent_run_id=new_row.agent_run_id,
        evidence_rows=evidence_rows,
        export_unlocked=False,
        human_approved=False,
    )


async def approve_cv_version(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    version_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    content_sha256: str,
) -> CvStudioPayload:
    parent = await get_version(session, workspace_id=workspace_id, version_id=version_id)
    if parent.status == "approved":
        raise ConflictError("version is already approved")
    expected = cv_document_sha256(version_id=str(parent.id), document=parent.document_json)
    if content_sha256 != expected:
        raise ForbiddenError("content hash does not match the document being approved")
    doc_hash = expected
    approval = Approval(
        workspace_id=workspace_id,
        subject_type="cv_version",
        subject_id=parent.id,
        agent_run_id=parent.agent_run_id,
        owner_user_id=actor_user_id,
        artifact_type="tailored_cv",
        artifact_version=1,
        content_sha256=content_sha256,
        status="approved",
        decided_by=actor_user_id,
        decided_at=datetime.now(UTC),
    )
    session.add(approval)
    await session.flush()
    approved = await create_approved_version(
        session,
        workspace_id=workspace_id,
        parent_version_id=parent.id,
        approval_id=approval.id,
        pdf_sha256=doc_hash,
        verifier_report=parent.verifier_report_json,
    )
    if parent.job_id:
        app = await get_application_for_job(
            session,
            workspace_id=workspace_id,
            job_id=parent.job_id,
        )
        if app is not None:
            await link_approved_version_to_application(
                session,
                workspace_id=workspace_id,
                application_id=app.id,
                cv_version_id=approved.id,
            )
    return await load_studio_for_version(
        session,
        workspace_id=workspace_id,
        version_id=approved.id,
    )


async def export_cv_bytes(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    version_id: uuid.UUID,
    fmt: str,
) -> tuple[bytes, str, str]:
    studio = await load_studio_for_version(
        session,
        workspace_id=workspace_id,
        version_id=version_id,
    )
    if fmt == "pdf" and not studio.export.pdf_allowed:
        raise ForbiddenError("PDF download is not allowed for this version")
    if fmt == "tex" and not studio.export.tex_allowed:
        raise ForbiddenError("LaTeX download is not allowed for this version")
    version = await get_version(session, workspace_id=workspace_id, version_id=version_id)
    doc = CVDocument.model_validate(version.document_json)
    catalog = await load_verified_evidence_catalog(session, workspace_id=workspace_id)
    artifact_verified = studio.artifact_verified
    human_approved = studio.status == "approved"
    is_final = studio.export.is_final
    if is_final:
        assert_download_allowed(
            final=True,
            export_unlocked=artifact_verified and human_approved,
            artifact_verified=artifact_verified,
            human_approved=human_approved,
        )
    is_draft = not is_final
    view = build_render_view(doc, catalog, is_draft=is_draft)
    if fmt == "pdf":
        data = render_cv_pdf(view)
        return data, "application/pdf", f"cv-{version_id}.pdf"
    if fmt == "tex":
        text = render_cv_latex(view)
        return text.encode("utf-8"), "application/x-tex", f"cv-{version_id}.tex"
    raise ConflictError(f"unsupported export format {fmt!r}")


async def run_status_for_studio(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID | None,
) -> str | None:
    if run_id is None:
        return None
    row = await session.scalar(
        select(AgentRun).where(
            AgentRun.workspace_id == workspace_id,
            AgentRun.id == run_id,
        ),
    )
    return row.status if row else None
