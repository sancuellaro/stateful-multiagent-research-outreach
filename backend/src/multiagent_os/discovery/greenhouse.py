"""Greenhouse Job Board API."""

from __future__ import annotations

import re

from multiagent_os.discovery.board_http import fetch_board_json
from multiagent_os.discovery.types import NormalizedJob

_TAG_RE = re.compile(r"<[^>]+>")


def _plain(html: str | None) -> str | None:
    if not html:
        return None
    text = _TAG_RE.sub(" ", html)
    return " ".join(text.split()).strip() or None


def parse_greenhouse_payload(data: object, *, board_token: str) -> list[NormalizedJob]:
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
        absolute_url = row.get("absolute_url")
        if job_id is None or not title or not absolute_url:
            continue
        location = row.get("location")
        location_name = None
        if isinstance(location, dict):
            location_name = location.get("name")
        elif isinstance(location, str):
            location_name = location
        content = row.get("content")
        description = _plain(content if isinstance(content, str) else None)
        company = row.get("company_name")
        jobs.append(
            NormalizedJob(
                external_id=str(job_id),
                title=str(title),
                company_name=str(company) if company else None,
                location=str(location_name) if location_name else None,
                apply_url=absolute_url,
                description_text=description,
                is_remote=_guess_remote(location_name),
                provider="greenhouse",
                raw_payload={
                    k: row[k]
                    for k in ("id", "title", "absolute_url", "location", "updated_at")
                    if k in row
                },
            ),
        )
    return jobs


def _guess_remote(location_name: str | None) -> bool | None:
    if not location_name:
        return None
    lowered = location_name.lower()
    if "remote" in lowered:
        return True
    return None


class GreenhouseJobSource:
    def __init__(self, board_token: str) -> None:
        self._token = board_token.strip()

    async def list_jobs(self) -> list[NormalizedJob]:
        url = f"https://boards-api.greenhouse.io/v1/boards/{self._token}/jobs?content=true"
        data = await fetch_board_json(url)
        return parse_greenhouse_payload(data, board_token=self._token)
