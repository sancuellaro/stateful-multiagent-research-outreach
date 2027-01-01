"""Approval queue API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class QueueItemSummary(BaseModel):
    queue_id: str
    kind: Literal["outreach_draft", "tailored_cv"]
    title: str
    preview: str
    channel: str | None
    status: str
    run_status: str | None
    approval_id: str | None = None
    cv_version_id: str | None = None
    run_id: str | None = None
    job_id: str | None = None
    updated_at: datetime


class QueueItemDetail(BaseModel):
    queue_id: str
    kind: Literal["outreach_draft", "tailored_cv"]
    approval_id: str | None = None
    cv_version_id: str | None = None
    run_id: str | None = None
    job_id: str | None = None
    artifact_type: str | None = None
    status: str
    run_status: str | None = None
    artifact_version: int
    content_sha256: str | None = None
    channel: str | None = None
    language: str | None = None
    subject: str | None = None
    original_body: str
    draft_body: str
    claims: list[dict[str, Any]]
    lint_warnings: list[str]
    verifier_warnings: list[str]
    character_limit: int | None
    character_count: int
    manual_sent_at: str | None = None
    follow_up_due_at: str | None = None


class MarkManualSendRequest(BaseModel):
    follow_up_days: int = Field(default=7, ge=1, le=90)


class MarkManualSendResponse(BaseModel):
    sent_at: str
    follow_up_due_at: str
