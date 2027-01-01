"""CV version API schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field

from multiagent_os.cv.versions.diff import (
    CvStructuralDiff,
    DiffAdded,
    DiffMoved,
    DiffRemoved,
    DiffReworded,
)


class CvDiffResponse(CvStructuralDiff):
    """Structural diff between two immutable CV versions."""


class CvVersionSummary(BaseModel):
    id: str
    job_id: str | None
    parent_version_id: str | None
    status: str
    change_reason: str | None
    approval_id: str | None
    pdf_sha256: str | None
    prompt_versions: dict[str, str] = Field(default_factory=dict)
    model_versions: dict[str, str] = Field(default_factory=dict)


class CvStudioResponse(BaseModel):
    """Document Studio payload (re-export of cv.studio models for OpenAPI)."""

    version_id: str
    parent_version_id: str | None
    job_id: str
    application_id: str | None
    status: str
    change_reason: str | None
    document: dict[str, object]
    claims: list[dict[str, object]]
    diff_base_version_id: str | None
    export: dict[str, object]
    approval: dict[str, object]
    verifier_report: dict[str, object] | None
    run_status: str | None = None
    artifact_verified: bool = False


class CvClaimEditRequest(BaseModel):
    claim_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=2000)
    change_reason: str = Field(default="inline_edit", max_length=512)


class CvApproveRequest(BaseModel):
    content_sha256: str = Field(min_length=64, max_length=64)


__all__ = [
    "CvApproveRequest",
    "CvClaimEditRequest",
    "CvDiffResponse",
    "CvStudioResponse",
    "CvVersionSummary",
    "DiffAdded",
    "DiffMoved",
    "DiffRemoved",
    "DiffReworded",
]
