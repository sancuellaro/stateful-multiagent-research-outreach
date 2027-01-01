"""Pydantic models for job-description parsing and role-fit matching."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class QuotedItem(BaseModel):
    """One JD line item with a verbatim quote for validation."""

    label: str = Field(min_length=1, max_length=512)
    source_quote: str = Field(min_length=1, max_length=4000)


class SalaryRange(BaseModel):
    stated_text: str = Field(min_length=1, max_length=512)
    source_quote: str = Field(min_length=1, max_length=4000)


class JobRequirementsDraft(BaseModel):
    """Structured LLM output before quote validation."""

    title: str = Field(min_length=1, max_length=512)
    seniority_asked: str | None = Field(default=None, max_length=128)
    must_have: list[QuotedItem] = Field(default_factory=list)
    nice_to_have: list[QuotedItem] = Field(default_factory=list)
    responsibilities: list[QuotedItem] = Field(default_factory=list)
    location_timezone_rules: list[QuotedItem] = Field(default_factory=list)
    work_authorization: QuotedItem | None = None
    onsite_requirement: QuotedItem | None = None
    salary: SalaryRange | None = None
    language: str | None = Field(default=None, max_length=128)


class JobRequirements(JobRequirementsDraft):
    """Validated requirements (every source_quote found in the JD text)."""

    @model_validator(mode="after")
    def salary_only_when_stated(self) -> JobRequirements:
        if self.salary is not None and not self.salary.source_quote.strip():
            raise ValueError("salary requires source_quote")
        return self


RequirementCategory = Literal[
    "must_have",
    "nice_to_have",
    "responsibility",
    "location_timezone",
    "work_authorization",
    "onsite",
]

MatchStatus = Literal["met", "partial", "gap"]


class RoleFitMatrixRow(BaseModel):
    requirement: str
    category: RequirementCategory
    status: MatchStatus
    evidence_ids: list[uuid.UUID] = Field(default_factory=list)
    rationale: str


class GapPlanAction(BaseModel):
    requirement: str
    action: Literal["learn", "build", "do_not_apply"]
    notes: str = Field(min_length=1, max_length=2000)


class RoleFitPlanDraft(BaseModel):
    """LLM framing output — never includes a numeric fit score."""

    hard_blocker_notes: list[str] = Field(default_factory=list)
    framing_advice: list[str] = Field(min_length=1)
    gap_plan: list[GapPlanAction] = Field(default_factory=list)

    @model_validator(mode="after")
    def no_score_field(self) -> RoleFitPlanDraft:
        return self


class RoleFitResult(BaseModel):
    requirements: JobRequirements
    matrix: list[RoleFitMatrixRow]
    fit_score: float = Field(ge=0.0, le=100.0)
    plan: RoleFitPlanDraft
