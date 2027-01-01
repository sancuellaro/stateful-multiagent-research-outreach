"""Ranking and dedup schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RankingPreferences(BaseModel):
    role_keywords: list[str] = Field(default_factory=list)
    excluded_terms: list[str] = Field(default_factory=list)
    salary_floor_usd: float | None = None
    require_remote_utc5_compatible: bool = False


class PrefilterReason(BaseModel):
    code: str
    message: str
    passed: bool


class PrefilterResult(BaseModel):
    score: float
    reasons: list[PrefilterReason] = Field(default_factory=list)
