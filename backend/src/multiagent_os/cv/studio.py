"""Server-side Document Studio view (claim status from verifier report only)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from multiagent_os.cv.render.export_policy import final_export_allowed
from multiagent_os.cv.schema import CVDocument
from multiagent_os.cv.versions.flatten import flatten_cv_document
from multiagent_os.cv.versions.hash import cv_document_sha256
from multiagent_os.db.models import CvVersion, Evidence

ClaimStudioStatus = Literal["pass", "blocked", "unverified"]


class ClaimStudioView(BaseModel):
    claim_id: str
    path: str
    text: str
    evidence_ids: list[str]
    evidence_summaries: list[str] = Field(default_factory=list)
    status: ClaimStudioStatus


class StudioExportFlags(BaseModel):
    pdf_allowed: bool
    tex_allowed: bool
    is_final: bool


class StudioApprovalBinding(BaseModel):
    content_sha256: str
    artifact_version: int = 1
    approval_id: str | None = None
    run_id: str | None = None


class CvStudioPayload(BaseModel):
    version_id: str
    parent_version_id: str | None
    job_id: str
    application_id: str | None
    status: str
    change_reason: str | None
    document: dict[str, Any]
    claims: list[ClaimStudioView]
    diff_base_version_id: str | None
    export: StudioExportFlags
    approval: StudioApprovalBinding
    verifier_report: dict[str, Any] | None
    run_status: str | None = None
    artifact_verified: bool = False


def _claim_status_map(verifier_report: dict[str, Any] | None) -> dict[str, ClaimStudioStatus]:
    if not verifier_report:
        return {}
    out: dict[str, ClaimStudioStatus] = {}
    for row in verifier_report.get("claim_results") or []:
        cid = str(row.get("claim_id", ""))
        if not cid:
            continue
        if row.get("status") == "blocked":
            out[cid] = "blocked"
        else:
            out[cid] = "pass"
    return out


def _evidence_lookup(rows: list[Evidence]) -> dict[str, str]:
    return {
        str(row.id): (row.summary or row.title or "").strip()
        for row in rows
        if row.summary or row.title
    }


def build_studio_payload(
    version: CvVersion,
    *,
    application_id: uuid.UUID | None,
    agent_run_id: uuid.UUID | None,
    evidence_rows: list[Evidence],
    export_unlocked: bool = False,
    human_approved: bool = False,
    run_status: str | None = None,
) -> CvStudioPayload:
    doc = CVDocument.model_validate(version.document_json)
    status_by_claim = _claim_status_map(version.verifier_report_json)
    summaries = _evidence_lookup(evidence_rows)
    claims: list[ClaimStudioView] = []
    for flat in flatten_cv_document(doc):
        st = status_by_claim.get(flat.claim_id, "unverified")
        claims.append(
            ClaimStudioView(
                claim_id=flat.claim_id,
                path=flat.path,
                text=flat.text,
                evidence_ids=list(flat.evidence_ids),
                evidence_summaries=[
                    summaries[eid] for eid in flat.evidence_ids if eid in summaries
                ],
                status=st,
            ),
        )
    artifact_verified = bool((version.verifier_report_json or {}).get("artifact_verified"))
    is_final = version.status == "approved"
    final_ok = final_export_allowed(
        export_unlocked=export_unlocked or is_final,
        artifact_verified=artifact_verified,
        human_approved=human_approved or is_final,
    )
    pdf_allowed = version.status == "draft" or final_ok
    tex_allowed = pdf_allowed
    content_hash = cv_document_sha256(
        version_id=str(version.id),
        document=version.document_json,
    )
    return CvStudioPayload(
        version_id=str(version.id),
        parent_version_id=str(version.parent_version_id) if version.parent_version_id else None,
        job_id=str(version.job_id) if version.job_id else "",
        application_id=str(application_id) if application_id else None,
        status=version.status,
        change_reason=version.change_reason,
        document=version.document_json,
        claims=claims,
        diff_base_version_id=(
            str(version.parent_version_id) if version.parent_version_id else None
        ),
        export=StudioExportFlags(
            pdf_allowed=pdf_allowed,
            tex_allowed=tex_allowed,
            is_final=is_final,
        ),
        approval=StudioApprovalBinding(
            content_sha256=content_hash,
            artifact_version=1,
            approval_id=str(version.approval_id) if version.approval_id else None,
            run_id=str(agent_run_id) if agent_run_id else None,
        ),
        verifier_report=version.verifier_report_json,
        run_status=run_status,
        artifact_verified=artifact_verified,
    )
