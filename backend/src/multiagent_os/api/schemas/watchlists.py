"""Watchlist and discovery-agent HTTP schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class WatchlistCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    provider: str = Field(min_length=1, max_length=32)
    board_token: str = Field(min_length=1, max_length=128)
    keywords: list[str] = Field(default_factory=list)
    remote_only: bool = False
    region_filter: str | None = Field(default=None, max_length=128)
    lever_region: str = Field(default="us", max_length=8)


class WatchlistResponse(BaseModel):
    id: str
    name: str
    provider: str
    board_token: str
    keywords: list[str]
    remote_only: bool
    region_filter: str | None
    lever_region: str
    enabled: bool
    last_refresh_at: datetime | None


class WatchlistSyncResponse(BaseModel):
    seen: int
    closed: int
    ranked: int


class DiscoveryRunRequest(BaseModel):
    keywords: list[str] = Field(default_factory=list)
    region: str | None = Field(default=None, max_length=128)
    remote_only: bool = False
    use_search: bool = True


class DiscoveryStepResponse(BaseModel):
    name: str
    detail: str


class DiscoveryRunResponse(BaseModel):
    keywords: list[str]
    watchlists_synced: int
    jobs_seen: int
    boards_added: int
    pages_fetched: int
    ranked: int
    search_used: bool
    steps: list[DiscoveryStepResponse]
    top_opportunities: list[dict[str, Any]]
