"""Deterministic context gathering for interview prep."""

from __future__ import annotations

import uuid
from typing import Any

from multiagent_os.agents.interview_prep.schemas import (
    MAX_QUESTIONS_PER_CATEGORY,
    CategoryPlanItem,
    GatherBundle,
)
from multiagent_os.knowledge.role_adaptation_schemas import JobRequirements, RoleFitMatrixRow


def _company_summary(company_brief: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("name", "industry", "summary", "mission"):
        raw = company_brief.get(key)
        if isinstance(raw, str) and raw.strip():
            parts.append(raw.strip())
    highlights = company_brief.get("highlights")
    if isinstance(highlights, list):
        for item in highlights[:5]:
            if isinstance(item, str) and item.strip():
                parts.append(item.strip())
    return " · ".join(parts[:8])


def _matrix_rows(raw: list[dict[str, Any]]) -> list[RoleFitMatrixRow]:
    return [RoleFitMatrixRow.model_validate(row) for row in raw]


def build_gather_bundle(
    *,
    job_requirements: dict[str, Any],
    company_brief: dict[str, Any],
    role_fit_matrix: list[dict[str, Any]],
    role_fit_strategy: dict[str, Any],
    past_weak_spots: list[str],
) -> GatherBundle:
    req = JobRequirements.model_validate(job_requirements)
    matrix = _matrix_rows(role_fit_matrix)
    gaps = list(role_fit_strategy.get("gaps") or [])
    gap_topics = [row.requirement for row in matrix if row.status in {"gap", "partial"}]
    strength_ids: list[uuid.UUID] = []
    for raw in role_fit_strategy.get("top_strengths") or []:
        try:
            strength_ids.append(uuid.UUID(str(raw)))
        except ValueError:
            continue
    for row in matrix:
        if row.status == "met":
            strength_ids.extend(row.evidence_ids)
    strength_ids = list(dict.fromkeys(strength_ids))
    weak = [w.strip() for w in past_weak_spots if isinstance(w, str) and w.strip()]
    must_topics = [item.label for item in req.must_have]
    resp_topics = [item.label for item in req.responsibilities]
    return GatherBundle(
        opportunity_title=req.title,
        company_summary=_company_summary(company_brief),
        requirement_topics=must_topics[:12],
        responsibility_topics=resp_topics[:12],
        fit_gaps=gaps[:12],
        weak_spots=weak[:12],
        strength_evidence_ids=strength_ids[:20],
        gap_row_topics=gap_topics[:12],
    )


def build_coverage_plan(bundle: GatherBundle) -> list[dict[str, Any]]:
    tech_focus = bundle.requirement_topics[:3] or bundle.fit_gaps[:2] or ["core stack"]
    sd_focus = bundle.responsibility_topics[:3] or tech_focus[:2]
    behavioral_focus = (bundle.weak_spots[:2] + bundle.fit_gaps[:2])[:4] or ["collaboration"]
    project_focus = bundle.gap_row_topics[:2] or ["recent project impact"]
    items = [
        CategoryPlanItem(
            category="technical",
            target_count=min(3, MAX_QUESTIONS_PER_CATEGORY),
            focus_topics=tech_focus,
        ),
        CategoryPlanItem(
            category="system_design",
            target_count=min(2, MAX_QUESTIONS_PER_CATEGORY),
            focus_topics=sd_focus,
        ),
        CategoryPlanItem(
            category="behavioral",
            target_count=min(3, MAX_QUESTIONS_PER_CATEGORY),
            focus_topics=behavioral_focus,
        ),
        CategoryPlanItem(
            category="project_deep_dive",
            target_count=min(2, MAX_QUESTIONS_PER_CATEGORY),
            focus_topics=project_focus,
        ),
    ]
    return [item.model_dump(mode="json") for item in items]
