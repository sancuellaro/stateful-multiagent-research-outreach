"""Agent run API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class CreateRunRequest(BaseModel):
    graph_name: str = Field(default="research_pipeline", max_length=128)
    input: dict[str, Any] | None = None


class RunResponse(BaseModel):
    id: str
    graph_name: str
    status: str
    created_at: datetime
    updated_at: datetime
    last_error: str | None = None


class RunStateResponse(BaseModel):
    run_id: str
    run_status: str
    state: dict[str, Any]


class ResumeRunRequest(BaseModel):
    approval_id: str
    action: Literal["approve", "edit", "reject"]
    content_sha256: str = Field(min_length=64, max_length=64)
    artifact_version: int = Field(ge=1)
    comment: str | None = Field(default=None, max_length=2000)
    new_content: str | None = Field(default=None, max_length=8000)
    reject_reason: str | None = Field(default=None, max_length=2000)
    decision_idempotency_key: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def action_requires_fields(self) -> ResumeRunRequest:
        if self.action == "edit" and not (self.new_content and self.new_content.strip()):
            raise ValueError("edit requires new_content")
        if self.action == "reject" and not (self.reject_reason and self.reject_reason.strip()):
            raise ValueError("reject requires reject_reason")
        return self


class ResumeRunResponse(BaseModel):
    approval_id: str
    status: str
    artifact_version: int
    content_sha256: str
    idempotent_replay: bool = False
    lint_errors: list[str] = Field(default_factory=list)
    run_status: str | None = None
