"""Interview prep subgraph state."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class GenerateCategoryInput(TypedDict):
    category: str
    plan_item: dict[str, Any]
    gather_bundle: dict[str, Any]


class InterviewPrepState(TypedDict, total=False):
    job_requirements: dict[str, Any]
    company_brief: dict[str, Any]
    role_fit_matrix: list[dict[str, Any]]
    role_fit_strategy: dict[str, Any]
    past_weak_spots: list[str]
    gather_bundle: dict[str, Any]
    coverage_plan: list[dict[str, Any]]
    completed_categories: Annotated[list[str], operator.add]
    generated_questions: Annotated[list[dict[str, Any]], operator.add]
    questions: list[dict[str, Any]]
    disclaimer: str
    interview_prep_complete: bool
    failure: dict[str, Any]
