"""Approval decision API schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class SubmitApprovalRequest(BaseModel):
    action: Literal["approve", "edit", "reject"]
    content_sha256: str = Field(min_length=64, max_length=64)
    artifact_version: int = Field(ge=1)
    comment: str | None = Field(default=None, max_length=2000)
    new_content: str | None = Field(default=None, max_length=8000)
    reject_reason: str | None = Field(default=None, max_length=2000)
    decision_idempotency_key: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def action_requires_fields(self) -> SubmitApprovalRequest:
        if self.action == "edit" and not (self.new_content and self.new_content.strip()):
            raise ValueError("edit requires new_content")
        if self.action == "reject" and not (self.reject_reason and self.reject_reason.strip()):
            raise ValueError("reject requires reject_reason")
        return self


class SubmitApprovalResponse(BaseModel):
    approval_id: str
    status: str
    artifact_version: int
    content_sha256: str
    idempotent_replay: bool = False
    lint_errors: list[str] = Field(default_factory=list)
    run_status: str | None = None
