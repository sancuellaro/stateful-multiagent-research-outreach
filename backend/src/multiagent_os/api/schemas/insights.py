"""Opportunity matching insights schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SkillCoverageRow(BaseModel):
    requirement: str
    category: str
    opportunity_count: int
    coverage_ratio: float
    coverage_percent: float


class GapPriorityRow(BaseModel):
    requirement: str
    category: str
    gap_count: int
    partial_count: int
    priority_score: float
    study_topics: list[str]
    existing_study_brief_doc_id: str | None = None


class WeakSpotRow(BaseModel):
    doc_id: str
    topic: str
    opportunity_title: str | None = None
    session_id: str | None = None
    recorded_at: str | None = None


class StudyBriefIndexRow(BaseModel):
    doc_id: str
    title: str


class OpportunityMatchingInsightsResponse(BaseModel):
    sample_size: int
    scope_note: str
    skills: list[SkillCoverageRow]
    gaps: list[GapPriorityRow]
    study_briefs: list[StudyBriefIndexRow]
    weak_spots: list[WeakSpotRow]


class QuestionSetRow(BaseModel):
    id: str
    title: str
    source: str
    question_count: int
    doc_id: str


class MockSessionRow(BaseModel):
    session_id: str
    opportunity_title: str | None = None
    weak_spots: list[str] = Field(default_factory=list)
    run_status: str | None = None
    last_recorded_at: str | None = None


class PracticeOverviewResponse(BaseModel):
    question_sets: list[QuestionSetRow]
    mock_sessions: list[MockSessionRow]
    scope_note: str
