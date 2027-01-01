"""Deterministic opportunity prefilter (stage 1)."""

from __future__ import annotations

from multiagent_os.db.models import Job
from multiagent_os.opportunities.schemas import PrefilterReason, PrefilterResult, RankingPreferences

_UTC5_TOKENS = (
    "utc-5",
    "gmt-5",
    "bogota",
    "colombia",
    "americas",
    "latin america",
    "remote",
)


def _haystack(job: Job) -> str:
    return f"{job.title} {job.description_text or ''} {job.location or ''}".lower()


def remote_utc5_compatible(job: Job) -> bool:
    if job.is_remote is True:
        return True
    loc = (job.location or "").lower()
    return any(token in loc for token in _UTC5_TOKENS)


def prefilter_job(job: Job, prefs: RankingPreferences) -> PrefilterResult:
    reasons: list[PrefilterReason] = []
    score = 50.0
    hay = _haystack(job)

    if prefs.excluded_terms:
        hit = next((term for term in prefs.excluded_terms if term.lower() in hay), None)
        if hit:
            reasons.append(
                PrefilterReason(
                    code="excluded_term",
                    message=f"Listing mentions excluded term: {hit}",
                    passed=False,
                ),
            )
            score -= 40.0
        else:
            reasons.append(
                PrefilterReason(
                    code="excluded_term_clear",
                    message="No excluded terms matched",
                    passed=True,
                ),
            )

    if prefs.role_keywords:
        matched = [kw for kw in prefs.role_keywords if kw.lower() in hay]
        if matched:
            reasons.append(
                PrefilterReason(
                    code="role_keyword_match",
                    message=f"Matched role keywords: {', '.join(matched)}",
                    passed=True,
                ),
            )
            score += 15.0 * min(len(matched), 3)
        else:
            reasons.append(
                PrefilterReason(
                    code="role_keyword_miss",
                    message="No configured role keywords found",
                    passed=False,
                ),
            )
            score -= 25.0

    if prefs.require_remote_utc5_compatible:
        if remote_utc5_compatible(job):
            reasons.append(
                PrefilterReason(
                    code="remote_utc5_ok",
                    message="Remote or UTC-5 compatible location signal",
                    passed=True,
                ),
            )
            score += 10.0
        else:
            reasons.append(
                PrefilterReason(
                    code="remote_utc5_mismatch",
                    message="Not marked remote and no UTC-5/Americas location hint",
                    passed=False,
                ),
            )
            score -= 35.0

    if prefs.salary_floor_usd is not None and job.salary_min is not None:
        try:
            stated_min = float(job.salary_min)
        except (TypeError, ValueError):
            stated_min = None
        if stated_min is not None and stated_min < prefs.salary_floor_usd:
            reasons.append(
                PrefilterReason(
                    code="salary_below_floor",
                    message=(
                        f"Stated salary_min {stated_min} below floor {prefs.salary_floor_usd}"
                    ),
                    passed=False,
                ),
            )
            score -= 30.0
        elif stated_min is not None:
            reasons.append(
                PrefilterReason(
                    code="salary_floor_ok",
                    message="Stated salary meets configured floor",
                    passed=True,
                ),
            )
            score += 5.0

    if job.closed_at is not None:
        reasons.append(
            PrefilterReason(
                code="job_closed",
                message="Posting marked closed",
                passed=False,
            ),
        )
        score -= 50.0

    if job.duplicate_of_job_id is not None:
        reasons.append(
            PrefilterReason(
                code="duplicate_linked",
                message="Linked as duplicate of canonical job",
                passed=False,
            ),
        )
        score -= 15.0

    bounded = max(0.0, min(100.0, round(score, 2)))
    return PrefilterResult(score=bounded, reasons=reasons)
