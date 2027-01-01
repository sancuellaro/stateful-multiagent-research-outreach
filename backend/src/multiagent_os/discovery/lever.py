"""Lever public postings API."""

from __future__ import annotations

from multiagent_os.discovery.board_http import fetch_board_json
from multiagent_os.discovery.types import NormalizedJob


def parse_lever_payload(data: object) -> list[NormalizedJob]:
    if not isinstance(data, list):
        return []
    jobs: list[NormalizedJob] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        job_id = row.get("id")
        title = row.get("text")
        hosted = row.get("hostedUrl") or row.get("applyUrl")
        if not job_id or not title or not hosted:
            continue
        raw_categories = row.get("categories")
        categories = raw_categories if isinstance(raw_categories, dict) else {}
        location = categories.get("location")
        salary_min, salary_max, currency = _salary_range(row.get("salaryRange"))
        workplace = row.get("workplaceType")
        jobs.append(
            NormalizedJob(
                external_id=str(job_id),
                title=str(title),
                company_name=None,
                location=str(location) if location else None,
                apply_url=hosted,
                description_text=str(row.get("descriptionPlain"))
                if row.get("descriptionPlain")
                else None,
                is_remote=_remote_from_workplace(workplace),
                salary_min=salary_min,
                salary_max=salary_max,
                salary_currency=currency,
                provider="lever",
                raw_payload={
                    k: row[k]
                    for k in ("id", "text", "hostedUrl", "categories", "workplaceType", "createdAt")
                    if k in row
                },
            ),
        )
    return jobs


def _salary_range(raw: object) -> tuple[float | None, float | None, str | None]:
    if not isinstance(raw, dict):
        return None, None, None
    minimum = raw.get("min")
    maximum = raw.get("max")
    currency = raw.get("currency")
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
    if lowered == "remote":
        return True
    if lowered in {"hybrid", "onsite", "on-site"}:
        return False
    return None


class LeverJobSource:
    def __init__(self, company: str, *, region: str = "us") -> None:
        self._company = company.strip()
        self._region = region.strip().lower()

    async def list_jobs(self) -> list[NormalizedJob]:
        hosts = (
            ["https://api.eu.lever.co"]
            if self._region == "eu"
            else ["https://api.lever.co", "https://api.eu.lever.co"]
        )
        last_error: Exception | None = None
        for host in hosts:
            url = f"{host}/v0/postings/{self._company}?mode=json"
            try:
                data = await fetch_board_json(url)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                continue
            if isinstance(data, list):
                return parse_lever_payload(data)
        if last_error is not None:
            raise last_error
        return []
