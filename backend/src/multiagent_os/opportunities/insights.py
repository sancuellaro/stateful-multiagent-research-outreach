"""Aggregate opportunity-matching insights from stored role-fit matrices."""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.applications.constants import TERMINAL_STATUSES
from multiagent_os.db.models import Application, Job, JobOpportunityScore, KnowledgeDoc
from multiagent_os.knowledge.source_types import STUDY_BRIEF_SOURCE_TYPE, WEAK_SPOT_SOURCE_TYPE

_CATEGORY_WEIGHT: dict[str, float] = {
    "required_skill": 1.0,
    "required_experience": 1.0,
    "responsibility": 0.9,
    "nice_to_have": 0.45,
    "location_timezone": 0.35,
    "work_authorization": 0.8,
    "onsite": 0.3,
}

_STATUS_COVERAGE: dict[str, float] = {
    "met": 1.0,
    "partial": 0.5,
    "gap": 0.0,
}


def aggregate_skill_coverage(
    matrices: list[list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], int]:
    """Return skill rows and sample opportunity count."""
    sample_size = len(matrices)
    if sample_size == 0:
        return [], 0

    freq: dict[str, int] = defaultdict(int)
    coverage_sum: dict[str, float] = defaultdict(float)
    category_by_skill: dict[str, str] = {}

    for matrix in matrices:
        for row in matrix:
            req = str(row.get("requirement") or "").strip()
            if not req:
                continue
            status = str(row.get("status") or "gap")
            category = str(row.get("category") or "required_skill")
            freq[req] += 1
            coverage_sum[req] += _STATUS_COVERAGE.get(status, 0.0)
            category_by_skill.setdefault(req, category)

    skills: list[dict[str, Any]] = []
    for req, count in freq.items():
        avg = coverage_sum[req] / count
        skills.append(
            {
                "requirement": req,
                "category": category_by_skill.get(req, "required_skill"),
                "opportunity_count": count,
                "coverage_ratio": round(avg, 3),
                "coverage_percent": round(avg * 100, 1),
            },
        )
    skills.sort(key=lambda row: (-row["opportunity_count"], row["requirement"]))
    return skills[:40], sample_size


def aggregate_gaps(
    matrices: list[list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    gap_freq: dict[str, int] = defaultdict(int)
    partial_freq: dict[str, int] = defaultdict(int)
    category_by: dict[str, str] = {}

    for matrix in matrices:
        seen: set[str] = set()
        for row in matrix:
            req = str(row.get("requirement") or "").strip()
            if not req or req in seen:
                continue
            seen.add(req)
            status = str(row.get("status") or "gap")
            category = str(row.get("category") or "required_skill")
            category_by[req] = category
            if status == "gap":
                gap_freq[req] += 1
            elif status == "partial":
                partial_freq[req] += 1

    ranked: list[dict[str, Any]] = []
    all_reqs = set(gap_freq) | set(partial_freq)
    for req in all_reqs:
        g = gap_freq.get(req, 0)
        p = partial_freq.get(req, 0)
        cat = category_by.get(req, "required_skill")
        weight = _CATEGORY_WEIGHT.get(cat, 0.5)
        score = (g + 0.5 * p) * weight
        ranked.append(
            {
                "requirement": req,
                "category": cat,
                "gap_count": g,
                "partial_count": p,
                "priority_score": round(score, 3),
                "study_topics": [req],
            },
        )
    ranked.sort(key=lambda row: (-row["priority_score"], row["requirement"]))
    return ranked[:25]


async def load_active_matrices(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> list[list[dict[str, Any]]]:
    """Matrices for opportunities with a non-terminal application or top role-fit scores."""
    active_jobs = (
        await session.scalars(
            select(Application.job_id).where(
                Application.workspace_id == workspace_id,
                Application.status.notin_(tuple(TERMINAL_STATUSES)),
            ),
        )
    ).all()
    active_set = set(active_jobs)

    scores = (
        await session.scalars(
            select(JobOpportunityScore).where(
                JobOpportunityScore.workspace_id == workspace_id,
                JobOpportunityScore.role_fit_matrix.isnot(None),
            ),
        )
    ).all()
    if not scores:
        return []

    job_ids = {s.job_id for s in scores}
    jobs = (
        await session.scalars(
            select(Job).where(
                Job.workspace_id == workspace_id,
                Job.id.in_(job_ids),
                Job.duplicate_of_job_id.is_(None),
                Job.closed_at.is_(None),
            ),
        )
    ).all()
    open_jobs = {j.id for j in jobs}

    matrices: list[list[dict[str, Any]]] = []
    for score in scores:
        if score.job_id not in open_jobs:
            continue
        if active_set and score.job_id not in active_set:
            continue
        raw = score.role_fit_matrix or []
        if isinstance(raw, list) and raw:
            matrices.append([dict(row) for row in raw if isinstance(row, dict)])

    if not matrices:
        for score in scores[:15]:
            if score.job_id not in open_jobs:
                continue
            raw = score.role_fit_matrix or []
            if isinstance(raw, list) and raw:
                matrices.append([dict(row) for row in raw if isinstance(row, dict)])
    return matrices


async def load_study_brief_index(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> list[dict[str, str]]:
    docs = (
        await session.scalars(
            select(KnowledgeDoc)
            .where(
                KnowledgeDoc.workspace_id == workspace_id,
                KnowledgeDoc.source_type == STUDY_BRIEF_SOURCE_TYPE,
            )
            .order_by(KnowledgeDoc.created_at.desc())
            .limit(30),
        )
    ).all()
    out: list[dict[str, str]] = []
    for doc in docs:
        title = doc.title
        try:
            payload = json.loads(doc.body_text or "{}")
            title = str(payload.get("opportunity_title") or doc.title)
        except json.JSONDecodeError:
            pass
        out.append({"doc_id": str(doc.id), "title": title})
    return out


async def load_weak_spots(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> list[dict[str, Any]]:
    docs = (
        await session.scalars(
            select(KnowledgeDoc)
            .where(
                KnowledgeDoc.workspace_id == workspace_id,
                KnowledgeDoc.source_type == WEAK_SPOT_SOURCE_TYPE,
            )
            .order_by(KnowledgeDoc.created_at.desc())
            .limit(50),
        )
    ).all()
    spots: list[dict[str, Any]] = []
    for doc in docs:
        try:
            payload = json.loads(doc.body_text or "{}")
        except json.JSONDecodeError:
            continue
        spots.append(
            {
                "doc_id": str(doc.id),
                "topic": str(payload.get("topic") or doc.title),
                "opportunity_title": payload.get("opportunity_title"),
                "session_id": payload.get("session_id"),
                "recorded_at": doc.created_at.isoformat() if doc.created_at else None,
            },
        )
    return spots


async def build_opportunity_matching_insights(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> dict[str, Any]:
    matrices = await load_active_matrices(session, workspace_id=workspace_id)
    skills, sample_size = aggregate_skill_coverage(matrices)
    gaps = aggregate_gaps(matrices)
    briefs = await load_study_brief_index(session, workspace_id=workspace_id)
    weak_spots = await load_weak_spots(session, workspace_id=workspace_id)

    for gap in gaps:
        topic = gap["requirement"]
        match = next((b for b in briefs if topic.lower() in b["title"].lower()), None)
        gap["existing_study_brief_doc_id"] = match["doc_id"] if match else None

    return {
        "sample_size": sample_size,
        "scope_note": "Aggregated from your workspace opportunities only — not market-wide data.",
        "skills": skills,
        "gaps": gaps,
        "study_briefs": briefs,
        "weak_spots": weak_spots,
    }
