"""HTTP client restricted to known public job-board API hosts."""

from __future__ import annotations

from typing import Final

import httpx

from multiagent_os.core.exceptions import SafeFetchDenied

_ALLOWED_HOSTS: Final = frozenset(
    {
        "boards-api.greenhouse.io",
        "api.lever.co",
        "api.eu.lever.co",
        "api.ashbyhq.com",
    },
)
_TIMEOUT: Final = httpx.Timeout(15.0, connect=10.0)
_USER_AGENT: Final = "MultiagentOS-JobDiscovery/0.1 (+https://github.com/sancuellaro/stateful-multiagent-research-outreach)"


async def fetch_board_json(url: str) -> object:
    parsed = httpx.URL(url)
    if parsed.scheme not in {"http", "https"}:
        raise SafeFetchDenied("Board API must use HTTP or HTTPS")
    host = parsed.host
    if host not in _ALLOWED_HOSTS:
        raise SafeFetchDenied("Job board host not allowlisted")
    async with httpx.AsyncClient(
        timeout=_TIMEOUT, trust_env=False, headers={"User-Agent": _USER_AGENT}
    ) as client:
        response = await client.get(str(parsed))
    if response.status_code >= 400:
        msg = f"Board API returned HTTP {response.status_code}"
        raise SafeFetchDenied(msg)
    return response.json()
