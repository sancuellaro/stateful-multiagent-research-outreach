"""Interview prep question schemas (no employer-claimed real questions)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

InterviewCategory = Literal["technical", "system_design", "behavioral", "project_deep_dive"]

QuestionSource = Literal[
    "job_requirement",
    "company_context",
    "fit_gap",
    "weak_spot",
    "evidence_depth",
]

MAX_QUESTIONS_PER_CATEGORY = 4
DEFAULT_DISCLAIMER = (
    "Practice questions tailored to this opportunity and your materials. "
    "They are not real questions from the employer."
)


class StudyChunkLink(BaseModel):
    chunk_id: uuid.UUID
    label: str = Field(min_length=1, max_length=256)


class StarOutline(BaseModel):
    """STAR prompts grounded in verified evidence — not a written answer."""

    evidence_ids: list[uuid.UUID] = Field(min_length=1)
    situation: str = Field(min_length=1, max_length=500)
    task: str = Field(min_length=1, max_length=500)
    action: str = Field(min_length=1, max_length=500)
    result: str = Field(min_length=1, max_length=500)

    @field_validator("evidence_ids")
    @classmethod
    def unique_evidence(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        deduped = list(dict.fromkeys(value))
        if not deduped:
            raise ValueError("evidence_ids required")
        return deduped


class InterviewQuestionDraft(BaseModel):
    category: InterviewCategory
    prompt: str = Field(min_length=1, max_length=2000)
    likely_reason: str = Field(min_length=1, max_length=1000)
    source: QuestionSource
    rubric_points: list[str] = Field(min_length=1, max_length=8)
    evidence_ids: list[uuid.UUID] = Field(default_factory=list)
    study_links: list[StudyChunkLink] = Field(default_factory=list)
    star_outline: StarOutline | None = None


class InterviewQuestion(InterviewQuestionDraft):
    question_id: str = Field(min_length=1, max_length=64)


class CategoryPlanItem(BaseModel):
    category: InterviewCategory
    target_count: int = Field(ge=1, le=MAX_QUESTIONS_PER_CATEGORY)
    focus_topics: list[str] = Field(default_factory=list, max_length=12)


class CoveragePlan(BaseModel):
    items: list[CategoryPlanItem] = Field(min_length=1)


class GatherBundle(BaseModel):
    opportunity_title: str = Field(min_length=1, max_length=512)
    company_summary: str = Field(default="")
    requirement_topics: list[str] = Field(default_factory=list)
    responsibility_topics: list[str] = Field(default_factory=list)
    fit_gaps: list[str] = Field(default_factory=list)
    weak_spots: list[str] = Field(default_factory=list)
    strength_evidence_ids: list[uuid.UUID] = Field(default_factory=list)
    gap_row_topics: list[str] = Field(default_factory=list)
    study_links_by_topic: dict[str, list[StudyChunkLink]] = Field(default_factory=dict)


class InterviewPrepFailure(BaseModel):
    code: Literal["input_invalid", "generate_failed", "quality_failed"]
    message: str


class InterviewPrepOutput(BaseModel):
    disclaimer: str = Field(default=DEFAULT_DISCLAIMER)
    questions: list[InterviewQuestion] = Field(default_factory=list)
    gather: GatherBundle
    coverage_plan: CoveragePlan
