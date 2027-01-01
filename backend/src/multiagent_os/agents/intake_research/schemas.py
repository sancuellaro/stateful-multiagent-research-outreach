"""Intake / research subgraph schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from multiagent_os.knowledge.role_adaptation_schemas import JobRequirements
from multiagent_os.research.schemas import CompanyBrief

ALLOWED_INTAKE_TOOLS: frozenset[str] = frozenset(
    {
        "fetch_public_page",
        "research_company",
        "search_my_knowledge",
    },
)

MAX_RESEARCH_ITERATIONS = 6


class ResearchQuestion(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=512)
    answered: bool = False


class ToolCallPlan(BaseModel):
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class IntakeFailure(BaseModel):
    code: Literal["input_invalid", "validation_failed", "max_iterations", "tool_denied"]
    message: str = Field(min_length=1, max_length=1024)


class IntakeResearchOutput(BaseModel):
    job_requirements: JobRequirements | None = None
    company_brief: CompanyBrief | None = None
    unanswered_questions: list[str] = Field(default_factory=list)
    failure: IntakeFailure | None = None
