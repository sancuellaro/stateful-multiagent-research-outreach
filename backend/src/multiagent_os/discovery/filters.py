"""Client-side filters on normalized jobs (watchlist preferences)."""

from __future__ import annotations

from multiagent_os.discovery.types import NormalizedJob


def apply_watchlist_filters(
    jobs: list[NormalizedJob],
    *,
    keywords: list[str] | None,
    remote_only: bool,
    region_filter: str | None,
) -> list[NormalizedJob]:
    filtered: list[NormalizedJob] = []
    lowered_keywords = [k.strip().lower() for k in (keywords or []) if k.strip()]
    region = (region_filter or "").strip().lower()

    for job in jobs:
        if remote_only and job.is_remote is not True:
            continue
        haystack = f"{job.title} {job.description_text or ''}".lower()
        if lowered_keywords and not any(word in haystack for word in lowered_keywords):
            continue
        if region:
            loc = (job.location or "").lower()
            if region not in loc and region not in haystack:
                continue
        filtered.append(job)
    return filtered
