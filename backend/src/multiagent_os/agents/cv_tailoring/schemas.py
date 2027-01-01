"""Tailoring decision and failure schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TailoringFailure(BaseModel):
    code: str
    message: str


class SelectionDecision(BaseModel):
    item_id: str = Field(min_length=1, max_length=128)
    included: bool
    reason: str = Field(min_length=1, max_length=512)


class OrderPlacement(BaseModel):
    item_id: str = Field(min_length=1, max_length=128)
    position: int = Field(ge=0)
    reason: str = Field(min_length=1, max_length=512)


class TargetAnalysis(BaseModel):
    job_title: str = ""
    jd_keywords: list[str] = Field(default_factory=list)
    must_have_labels: list[str] = Field(default_factory=list)
