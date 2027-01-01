"""Build a discovery JobSource client from a watchlist row."""

from __future__ import annotations

from multiagent_os.db.models import JobSource as JobSourceRow
from multiagent_os.discovery.ashby import AshbyJobSource
from multiagent_os.discovery.greenhouse import GreenhouseJobSource
from multiagent_os.discovery.lever import LeverJobSource
from multiagent_os.discovery.protocol import JobSource


def job_source_client(row: JobSourceRow) -> JobSource:
    provider = row.provider
    token = row.board_token
    if provider == "greenhouse":
        return GreenhouseJobSource(token)
    if provider == "lever":
        return LeverJobSource(token, region=row.lever_region or "us")
    if provider == "ashby":
        return AshbyJobSource(token)
    msg = f"Unsupported watchlist provider: {provider}"
    raise ValueError(msg)
