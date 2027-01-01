"""Schemas for the role-fit subgraph (strategy output; score is never from LLM)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field

MAX_RETRIEVE_CONCURRENCY = 4
MAX_CRITIC_REVISIONS = 1

FitStrategyRecommendation = Literal["apply", "apply_with_gap_plan", "skip"]


class RequirementWorkItem(BaseModel):
    """One row to retrieve and assess in parallel."""

    key: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=512)
    category: Literal[
        "must_have",
        "nice_to_have",
        "responsibility",
        "location_timezone",
        "work_authorization",
        "onsite",
    ]
    source_quote: str = Field(default="", max_length=4000)


class RoleFitFailure(BaseModel):
    code: Literal[
        "input_invalid",
        "retrieval_failed",
        "assess_failed",
        "strategy_failed",
    ]
    message: str


class AssessRowDraft(BaseModel):
    """LLM assess output for one requirement (no numeric score)."""

    key: str
    status: Literal["met", "partial", "gap"]
    evidence_ids: list[uuid.UUID] = Field(default_factory=list)
    rationale: str = Field(min_length=1, max_length=2000)


class FitStrategy(BaseModel):
    recommendation: FitStrategyRecommendation
    fit_score: float = Field(ge=0.0, le=100.0)
    top_strengths: list[uuid.UUID] = Field(
        default_factory=list,
        description="Verified evidence ids backing strongest met/partial rows",
    )
    gaps: list[str] = Field(default_factory=list)
    positioning_angle: str = Field(min_length=1, max_length=2000)
    questions_to_ask: list[str] = Field(default_factory=list)


class RoleFitSubgraphOutput(BaseModel):
    matrix: list[dict[str, object]]
    fit_score: float
    strategy: FitStrategy
    critic_notes: list[str] = Field(default_factory=list)
