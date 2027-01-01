"""Read models for opportunity list and detail (tenant-scoped)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import Application, Job, JobOpportunityScore


def _effective_score(score: JobOpportunityScore | None) -> float | None:
    if score is None:
        return None
    if score.role_fit_score is not None:
        return float(score.role_fit_score)
    return float(score.prefilter_score)


def _filtered_out_reasons(score: JobOpportunityScore | None) -> list[dict[str, Any]]:
    if score is None:
        return []
    reasons = list(score.prefilter_reasons or [])
    return [r for r in reasons if isinstance(r, dict) and r.get("passed") is False]


async def list_opportunities(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    min_score: float | None = None,
    include_filtered_out: bool = True,
    query: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    stmt = (
        select(Job, JobOpportunityScore, Application)
        .outerjoin(
            JobOpportunityScore,
            (JobOpportunityScore.workspace_id == Job.workspace_id)
            & (JobOpportunityScore.job_id == Job.id),
        )
        .outerjoin(
            Application,
            (Application.workspace_id == Job.workspace_id) & (Application.job_id == Job.id),
        )
        .where(
            Job.workspace_id == workspace_id,
            Job.duplicate_of_job_id.is_(None),
            Job.closed_at.is_(None),
        )
        .order_by(
            JobOpportunityScore.attention_rank.asc().nullslast(),
            Job.last_seen_at.desc().nullslast(),
        )
        .limit(max(1, min(limit, 500)))
    )
    if query and query.strip():
        needle = f"%{query.strip().lower()}%"
        stmt = stmt.where(
            or_(
                Job.title.ilike(needle),
                Job.company_name.ilike(needle),
                Job.location.ilike(needle),
            ),
        )

    rows = (await session.execute(stmt)).all()
    out: list[dict[str, Any]] = []
    for job, score, app in rows:
        reasons = _filtered_out_reasons(score)
        eff = _effective_score(score)
        if not include_filtered_out and reasons:
            continue
        if min_score is not None and (eff is None or eff < min_score):
            continue
        out.append(_serialize_row(job, score, app, effective_score=eff, filter_reasons=reasons))
    return out


async def get_opportunity(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    job_id: uuid.UUID,
) -> dict[str, Any] | None:
    job = await session.scalar(
        select(Job).where(Job.workspace_id == workspace_id, Job.id == job_id),
    )
    if job is None:
        return None
    score = await session.scalar(
        select(JobOpportunityScore).where(
            JobOpportunityScore.workspace_id == workspace_id,
            JobOpportunityScore.job_id == job_id,
        ),
    )
    app = await session.scalar(
        select(Application).where(
            Application.workspace_id == workspace_id,
            Application.job_id == job_id,
        ),
    )
    reasons = _filtered_out_reasons(score)
    eff = _effective_score(score)
    return _serialize_row(job, score, app, effective_score=eff, filter_reasons=reasons)


def _serialize_row(
    job: Job,
    score: JobOpportunityScore | None,
    app: Application | None,
    *,
    effective_score: float | None,
    filter_reasons: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "job_id": str(job.id),
        "company_id": str(job.company_id) if job.company_id else None,
        "company_name": job.company_name,
        "title": job.title,
        "location": job.location,
        "apply_url": job.apply_url,
        "is_remote": job.is_remote,
        "description_preview": (job.description_text or "")[:320] or None,
        "has_description": bool((job.description_text or "").strip()),
        "prefilter_score": float(score.prefilter_score) if score else None,
        "role_fit_score": float(score.role_fit_score)
        if score and score.role_fit_score is not None
        else None,
        "effective_score": effective_score,
        "attention_rank": score.attention_rank if score else None,
        "stale": bool(score.stale) if score else False,
        "prefilter_reasons": list(score.prefilter_reasons or []) if score else [],
        "filtered_out_reasons": filter_reasons,
        "role_fit_matrix": list(score.role_fit_matrix or [])
        if score and score.role_fit_matrix
        else [],
        "scored_at": score.scored_at if score else None,
        "application_id": str(app.id) if app else None,
        "application_status": app.status if app else None,
    }
