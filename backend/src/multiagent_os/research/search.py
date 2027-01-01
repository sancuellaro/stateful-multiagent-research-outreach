"""Optional web search for candidate company URLs (untrusted)."""

from __future__ import annotations

import uuid
from typing import Protocol

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.vault.service import decrypt_workspace_secret

SEARCH_RESULT_DISCLAIMER = (
    "Search results are untrusted hints; verify URLs before research or ingestion."
)


class SearchProvider(Protocol):
    async def find_company_urls(
        self,
        *,
        company_name: str,
        max_results: int = 5,
    ) -> list[str]: ...

    async def find_public_urls(
        self,
        *,
        query: str,
        max_results: int = 8,
    ) -> list[str]: ...


class NullSearchProvider:
    async def find_company_urls(
        self,
        *,
        company_name: str,
        max_results: int = 5,
    ) -> list[str]:
        _ = company_name, max_results
        return []

    async def find_public_urls(
        self,
        *,
        query: str,
        max_results: int = 8,
    ) -> list[str]:
        _ = query, max_results
        return []


class TavilySearchProvider:
    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    async def find_company_urls(
        self,
        *,
        company_name: str,
        max_results: int = 5,
    ) -> list[str]:
        query = f"{company_name} official website about careers blog documentation"
        return await self.find_public_urls(query=query, max_results=max_results)

    async def find_public_urls(
        self,
        *,
        query: str,
        max_results: int = 8,
    ) -> list[str]:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": self._api_key,
                    "query": query,
                    "search_depth": "basic",
                    "max_results": max_results,
                    "include_answer": False,
                },
            )
        if response.status_code >= 400:
            return []
        data = response.json()
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list):
            return []
        urls: list[str] = []
        for row in results:
            if isinstance(row, dict) and isinstance(row.get("url"), str):
                urls.append(row["url"])
        return urls


async def resolve_search_provider(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> SearchProvider:
    key = await decrypt_workspace_secret(
        session,
        workspace_id=workspace_id,
        provider="tavily",
    )
    if key:
        return TavilySearchProvider(key)
    return NullSearchProvider()
