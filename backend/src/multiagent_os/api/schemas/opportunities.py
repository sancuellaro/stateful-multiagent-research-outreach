"""Opportunity (Job + score) HTTP schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class OpportunitySummaryResponse(BaseModel):
    job_id: str
    company_id: str | None
    company_name: str
    title: str
    location: str | None
    apply_url: str | None
    is_remote: bool | None
    description_preview: str | None
    has_description: bool
    prefilter_score: float | None
    role_fit_score: float | None
    effective_score: float | None
    attention_rank: int | None
    stale: bool
    prefilter_reasons: list[dict[str, Any]]
    filtered_out_reasons: list[dict[str, Any]]
    role_fit_matrix: list[dict[str, Any]]
    scored_at: datetime | None = None
    application_id: str | None
    application_status: str | None


class PasteOpportunityRequest(BaseModel):
    title: str = Field(min_length=1, max_length=512)
    description_text: str | None = Field(default=None, max_length=100_000)
    apply_url: str | None = Field(default=None, max_length=2048)
    company_name: str | None = Field(default=None, max_length=255)
    page_url: str | None = Field(default=None, max_length=2048)


class PasteOpportunityResponse(BaseModel):
    job_id: str
    title: str
    company_name: str
