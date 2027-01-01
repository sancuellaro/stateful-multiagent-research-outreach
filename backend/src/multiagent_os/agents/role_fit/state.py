"""Checkpointed state for the role-fit subgraph."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from multiagent_os.knowledge.role_adaptation_schemas import RequirementCategory


class RetrieveOneInput(TypedDict):
    """Per-Send payload for parallel retrieval (not the full graph state)."""

    key: str
    label: str
    category: RequirementCategory
    source_quote: str


class RoleFitState(TypedDict, total=False):
    job_requirements: dict[str, Any]
    work_items: list[dict[str, Any]]
    completed_keys: Annotated[list[str], operator.add]
    matrix_rows: Annotated[list[dict[str, Any]], operator.add]
    assess_rows: list[dict[str, Any]]
    critic_notes: list[str]
    critic_revision_count: int
    needs_critic_revision: bool
    verified_evidence_ids: list[str]
    fit_score: float
    strategy: dict[str, Any]
    failure: dict[str, Any]
