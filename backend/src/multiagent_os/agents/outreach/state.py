"""State for outreach subgraph."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from multiagent_os.agents.outreach.schemas import OutreachChannel, OutreachLanguage, RecipientType


class OutreachState(TypedDict, total=False):
    recipient_type: RecipientType
    channel: OutreachChannel
    language: OutreachLanguage
    spanish_formality: str | None
    company_brief: dict[str, Any]
    role_fit_strategy: dict[str, Any]
    verified_evidence_ids: list[str]

    follow_up_index: int
    prior_bodies: list[str]
    saved_draft_ids: list[str]
    primary_approval_artifact: dict[str, Any]
    primary_approval_version: int

    angle: dict[str, Any]
    draft: dict[str, Any]
    critique_issues: list[str]
    revision_count: int
    needs_revision: bool
    lint_errors: list[str]
    failure: dict[str, Any]
    idempotency_keys: Annotated[list[str], operator.add]
