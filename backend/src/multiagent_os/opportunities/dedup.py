"""Link duplicate job rows (never delete)."""

from __future__ import annotations

import re
import uuid
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import Job, JobSource
from multiagent_os.opportunities.canonical import canonicalize_apply_url
from multiagent_os.opportunities.constants import TEXT_SIMILARITY_THRESHOLD

_WS = re.compile(r"\s+")


def normalize_fingerprint(company_name: str, title: str, location: str | None) -> str:
    parts = [
        _WS.sub(" ", company_name.strip().lower()),
        _WS.sub(" ", title.strip().lower()),
        _WS.sub(" ", (location or "").strip().lower()),
    ]
    return "|".join(parts)


def text_similarity(a: str | None, b: str | None) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a.strip().lower(), b.strip().lower()).ratio()


def _pick_canonical(jobs: list[Job]) -> Job:
    open_jobs = [j for j in jobs if j.closed_at is None]
    pool = open_jobs or jobs
    return min(pool, key=lambda j: (j.first_seen_at or j.created_at, str(j.id)))


async def deduplicate_workspace_jobs(session: AsyncSession, *, workspace_id: uuid.UUID) -> int:
    """Return count of jobs linked as duplicates."""
    jobs = (
        await session.scalars(
            select(Job).where(Job.workspace_id == workspace_id, Job.closed_at.is_(None))
        )
    ).all()
    sources = {
        row.id: row
        for row in (
            await session.scalars(select(JobSource).where(JobSource.workspace_id == workspace_id))
        ).all()
    }
    for job in jobs:
        job.canonical_apply_url = canonicalize_apply_url(job.apply_url)
        job.dedup_fingerprint = normalize_fingerprint(job.company_name, job.title, job.location)
        job.duplicate_of_job_id = None

    linked = 0

    def link_group(group: list[Job]) -> None:
        nonlocal linked
        if len(group) < 2:
            return
        canonical = _pick_canonical(group)
        for job in group:
            if job.id == canonical.id:
                continue
            job.duplicate_of_job_id = canonical.id
            linked += 1

    by_url: dict[str, list[Job]] = {}
    for job in jobs:
        if job.canonical_apply_url:
            by_url.setdefault(job.canonical_apply_url, []).append(job)
    for group in by_url.values():
        link_group(group)

    by_external: dict[tuple[uuid.UUID | None, str], list[Job]] = {}
    for job in jobs:
        if job.duplicate_of_job_id or not job.external_id:
            continue
        key = (job.job_source_id, job.external_id)
        by_external.setdefault(key, []).append(job)
    for group in by_external.values():
        link_group(group)

    by_fingerprint: dict[str, list[Job]] = {}
    for job in jobs:
        if job.duplicate_of_job_id:
            continue
        by_fingerprint.setdefault(job.dedup_fingerprint or "", []).append(job)
    for fingerprint, group in by_fingerprint.items():
        if not fingerprint:
            continue
        link_group(group)

    representatives = [j for j in jobs if j.duplicate_of_job_id is None]
    for i, left in enumerate(representatives):
        for right in representatives[i + 1 :]:
            if left.duplicate_of_job_id or right.duplicate_of_job_id:
                continue
            src_l = sources.get(left.job_source_id) if left.job_source_id else None
            src_r = sources.get(right.job_source_id) if right.job_source_id else None
            provider_l = src_l.provider if src_l else ""
            provider_r = src_r.provider if src_r else ""
            if provider_l and provider_l == provider_r:
                continue
            ratio = text_similarity(left.description_text, right.description_text)
            if ratio >= TEXT_SIMILARITY_THRESHOLD:
                canonical = _pick_canonical([left, right])
                duplicate = right if canonical.id == left.id else left
                if duplicate.duplicate_of_job_id is None:
                    duplicate.duplicate_of_job_id = canonical.id
                    linked += 1
    return linked
