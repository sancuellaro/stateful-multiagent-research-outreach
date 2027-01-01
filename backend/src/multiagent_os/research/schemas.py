"""Company research brief schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class SourcedClaim(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    source_url: str | None = Field(default=None, max_length=2048)
    source_quote: str | None = Field(default=None, max_length=8000)
    inferred: bool = False


class CompanyBrief(BaseModel):
    company_name: str = Field(min_length=1, max_length=255)
    product: SourcedClaim | None = None
    customers: list[SourcedClaim] = Field(default_factory=list)
    tech_stack_signals: list[SourcedClaim] = Field(default_factory=list)
    stage: SourcedClaim | None = None
    hiring_signals: list[SourcedClaim] = Field(default_factory=list)
    likely_pain_points: list[SourcedClaim] = Field(default_factory=list)
    talking_points: list[SourcedClaim] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)
    fetched_at: datetime
    cache_hit: bool = False


class CompanyBriefDraft(BaseModel):
    """LLM extraction shape before quote validation."""

    product: SourcedClaim | None = None
    customers: list[SourcedClaim] = Field(default_factory=list)
    tech_stack_signals: list[SourcedClaim] = Field(default_factory=list)
    stage: SourcedClaim | None = None
    hiring_signals: list[SourcedClaim] = Field(default_factory=list)
    likely_pain_points: list[SourcedClaim] = Field(default_factory=list)
    talking_points: list[SourcedClaim] = Field(default_factory=list)
