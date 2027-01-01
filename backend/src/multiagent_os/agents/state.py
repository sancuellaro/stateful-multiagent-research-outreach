"""LangGraph run state (JSON-serializable, no secrets or ORM)."""

from __future__ import annotations

import operator
from typing import Annotated, TypedDict


class ResearchRunState(TypedDict, total=False):
    """Checkpointed pipeline state for the research parent graph."""

    research_complete: bool
    fit_complete: bool
    outreach_complete: bool
    research_summary: str | None
    fit_summary: str | None
    outreach_summary: str | None
    side_effect_tokens: list[str]
    job_description_text: str
    company_name: str
    user_urls: list[str]
    company_domains: list[str]
    job_requirements: dict[str, object]
    company_brief: dict[str, object]
    intake_failure: dict[str, object]
    intake_unanswered: list[str]
    role_fit_matrix: list[dict[str, object]]
    role_fit_score: float | None
    role_fit_strategy: dict[str, object]
    role_fit_failure: dict[str, object]
    outreach_recipient_type: str
    outreach_channel: str
    outreach_language: str
    outreach_spanish_formality: str | None
    outreach_draft_ids: list[str]
    outreach_failure: dict[str, object]
    outreach_approval_artifact: dict[str, object]
    outreach_approval_version: int
    approval_id: str | None
    approval_complete: bool
    approval_content_sha256: str | None
    approval_artifact_version: int | None
    export_unlocked: bool
    run_status: str
    run_failure_code: str | None
    idempotency_keys: Annotated[list[str], operator.add]
    model_answers: dict[str, str]
