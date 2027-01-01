"""Persist opportunity scores and run two-stage ranking."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.core.config import get_settings
from multiagent_os.db.models import Job, JobOpportunityScore
from multiagent_os.knowledge.jd_validation import InvalidJobDescriptionError
from multiagent_os.knowledge.role_adaptation import analyze_role_fit, compute_role_fit_score
from multiagent_os.opportunities.constants import SCORER_VERSION
from multiagent_os.opportunities.dedup import deduplicate_workspace_jobs
from multiagent_os.opportunities.evidence_fingerprint import verified_evidence_fingerprint
from multiagent_os.opportunities.prefilter import prefilter_job
from multiagent_os.opportunities.schemas import PrefilterReason, RankingPreferences


async def mark_scores_stale_for_workspace(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> int:
    rows = (
        await session.scalars(
            select(JobOpportunityScore).where(JobOpportunityScore.workspace_id == workspace_id),
        )
    ).all()
    for row in rows:
        row.stale = True
    return len(rows)


async def rank_workspace_opportunities(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    preferences: RankingPreferences,
    user_id: uuid.UUID | None = None,
    top_n_role_fit: int | None = None,
    run_role_fit: bool = True,
) -> int:
    await deduplicate_workspace_jobs(session, workspace_id=workspace_id)
    evidence_fp = await verified_evidence_fingerprint(session, workspace_id=workspace_id)
    jobs = (
        await session.scalars(
            select(Job).where(Job.workspace_id == workspace_id, Job.closed_at.is_(None))
        )
    ).all()
    cfg = get_settings()
    top_n = top_n_role_fit or cfg.opportunity_role_fit_top_n

    prefiltered: list[tuple[Job, float, list[PrefilterReason]]] = []
    for job in jobs:
        result = prefilter_job(job, preferences)
        prefiltered.append((job, result.score, list(result.reasons)))

    prefiltered.sort(key=lambda row: (-row[1], row[0].title))
    role_fit_targets = {job.id for job, _score, _ in prefiltered[:top_n]} if run_role_fit else set()

    ranked = 0
    for attention_rank, (job, pre_score, reasons) in enumerate(prefiltered, start=1):
        role_fit_score = None
        matrix_json = None
        breakdown: dict[str, object] = {"prefilter_reasons": [r.model_dump() for r in reasons]}

        if job.id in role_fit_targets and (job.description_text or "").strip():
            try:
                fit = await analyze_role_fit(
                    session,
                    workspace_id=workspace_id,
                    jd_text=job.description_text or job.title,
                    user_id=user_id,
                )
                role_fit_score = compute_role_fit_score(fit.matrix)
                matrix_json = [row.model_dump(mode="json") for row in fit.matrix]
                breakdown["role_fit_plan"] = fit.plan.model_dump(mode="json")
            except InvalidJobDescriptionError as exc:
                reasons.append(
                    PrefilterReason(
                        code="role_fit_skipped",
                        message=str(exc),
                        passed=False,
                    ),
                )

        existing = await session.scalar(
            select(JobOpportunityScore).where(
                JobOpportunityScore.workspace_id == workspace_id,
                JobOpportunityScore.job_id == job.id,
            ),
        )
        now = datetime.now(UTC)
        payload = {
            "prefilter_score": pre_score,
            "prefilter_reasons": [r.model_dump() for r in reasons],
            "attention_rank": attention_rank,
            "role_fit_score": role_fit_score,
            "score_breakdown": breakdown,
            "role_fit_matrix": matrix_json,
            "scorer_version": SCORER_VERSION,
            "scored_at": now,
            "stale": False,
            "evidence_fingerprint": evidence_fp,
        }
        if existing is None:
            session.add(
                JobOpportunityScore(
                    workspace_id=workspace_id,
                    job_id=job.id,
                    **payload,
                ),
            )
        else:
            if not run_role_fit and existing.role_fit_matrix:
                payload["role_fit_score"] = existing.role_fit_score
                payload["role_fit_matrix"] = existing.role_fit_matrix
                if existing.score_breakdown:
                    payload["score_breakdown"] = {
                        **existing.score_breakdown,
                        "prefilter_reasons": payload["prefilter_reasons"],
                    }
            for key, value in payload.items():
                setattr(existing, key, value)
        ranked += 1
    return ranked
