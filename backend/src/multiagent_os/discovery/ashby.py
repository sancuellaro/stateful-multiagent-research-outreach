"""Ashby public job board API."""

from __future__ import annotations

from multiagent_os.discovery.board_http import fetch_board_json
from multiagent_os.discovery.types import NormalizedJob


def parse_ashby_payload(data: object) -> list[NormalizedJob]:
    if not isinstance(data, dict):
        return []
    rows = data.get("jobs")
    if not isinstance(rows, list):
        return []
    jobs: list[NormalizedJob] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        job_id = row.get("id")
        title = row.get("title")
        apply_url = row.get("applyUrl") or row.get("jobUrl")
        if not job_id or not title or not apply_url:
            continue
        location = row.get("location")
        location_name = location.get("name") if isinstance(location, dict) else None
        if location_name is None and isinstance(location, str):
            location_name = location
        salary_min, salary_max, currency = _compensation(row.get("compensation"))
        is_remote = row.get("isRemote")
        if not isinstance(is_remote, bool):
            is_remote = _remote_from_workplace(row.get("workplaceType"))
        jobs.append(
            NormalizedJob(
                external_id=str(job_id),
                title=str(title),
                company_name=None,
                location=str(location_name) if location_name else None,
                apply_url=apply_url,
                description_text=str(row.get("descriptionPlain"))
                if row.get("descriptionPlain")
                else None,
                is_remote=is_remote,
                salary_min=salary_min,
                salary_max=salary_max,
                salary_currency=currency,
                provider="ashby",
                raw_payload={
                    k: row[k]
                    for k in ("id", "title", "applyUrl", "location", "isRemote", "publishedAt")
                    if k in row
                },
            ),
        )
    return jobs


def _compensation(raw: object) -> tuple[float | None, float | None, str | None]:
    if not isinstance(raw, dict):
        return None, None, None
    tiers = raw.get("compensationTiers")
    if not isinstance(tiers, list) or not tiers:
        return None, None, None
    tier = tiers[0]
    if not isinstance(tier, dict):
        return None, None, None
    components = tier.get("components")
    if not isinstance(components, list) or not components:
        return None, None, None
    comp = components[0]
    if not isinstance(comp, dict):
        return None, None, None
    minimum = comp.get("minValue")
    maximum = comp.get("maxValue")
    currency = comp.get("currencyCode")
    try:
        sal_min = float(minimum) if minimum is not None else None
    except (TypeError, ValueError):
        sal_min = None
    try:
        sal_max = float(maximum) if maximum is not None else None
    except (TypeError, ValueError):
        sal_max = None
    return sal_min, sal_max, str(currency) if currency else None


def _remote_from_workplace(workplace: object) -> bool | None:
    if not isinstance(workplace, str):
        return None
    lowered = workplace.lower()
    if "remote" in lowered:
        return True
    if "on" in lowered and "site" in lowered:
        return False
    return None


class AshbyJobSource:
    def __init__(self, board_name: str) -> None:
        self._board = board_name.strip()

    async def list_jobs(self) -> list[NormalizedJob]:
        url = (
            f"https://api.ashbyhq.com/posting-api/job-board/{self._board}?includeCompensation=true"
        )
        data = await fetch_board_json(url)
        return parse_ashby_payload(data)
