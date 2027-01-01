"""Checkpointed state for intake / research subgraph."""

from __future__ import annotations

from typing import Any, TypedDict


class IntakeResearchState(TypedDict, total=False):
    job_description_text: str
    company_name: str
    user_urls: list[str]
    company_domains: list[str]

    job_requirements: dict[str, Any]
    company_brief: dict[str, Any]
    failure: dict[str, Any]

    questions: list[dict[str, Any]]
    unanswered_questions: list[str]
    research_iterations: int
    page_texts: dict[str, str]
    tool_trace: list[dict[str, Any]]
    validate_repairs: int
    synthesis_draft: dict[str, Any]
    _validation_error: str
