"""HTTP schemas for role-fit analysis."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RoleFitRequest(BaseModel):
    jd_text: str = Field(min_length=1, max_length=100_000)


class RoleFitMatrixRowResponse(BaseModel):
    requirement: str
    category: Literal[
        "must_have",
        "nice_to_have",
        "responsibility",
        "location_timezone",
        "work_authorization",
        "onsite",
    ]
    status: Literal["met", "partial", "gap"]
    evidence_ids: list[str]
    rationale: str


class GapPlanActionResponse(BaseModel):
    requirement: str
    action: Literal["learn", "build", "do_not_apply"]
    notes: str


class RoleFitPlanResponse(BaseModel):
    hard_blocker_notes: list[str]
    framing_advice: list[str]
    gap_plan: list[GapPlanActionResponse]


class RoleFitResponse(BaseModel):
    title: str
    fit_score: float
    matrix: list[RoleFitMatrixRowResponse]
    plan: RoleFitPlanResponse
