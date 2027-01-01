"""Job board source protocol (not the ORM JobSource watchlist row)."""

from __future__ import annotations

from typing import Protocol

from multiagent_os.discovery.types import NormalizedJob


class JobSource(Protocol):
    """Fetches published openings from one board API or manual input."""

    async def list_jobs(self) -> list[NormalizedJob]: ...
