"""Thin FastMCP client wrapper for agent workers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastmcp import Client
from fastmcp.client.transports.http import StreamableHttpTransport


@asynccontextmanager
async def mcp_client_session(
    *,
    base_url: str,
    bearer_token: str,
    timeout: float | None = 60.0,
) -> AsyncIterator[Client[Any]]:
    """Open a streamable-HTTP MCP session authenticated with a service JWT."""
    transport = StreamableHttpTransport(base_url, auth=bearer_token)
    async with Client(transport, timeout=timeout) as client:
        yield client


async def call_tool(
    client: Client[Any],
    name: str,
    arguments: dict[str, Any] | None = None,
) -> Any:
    """Call a tool and return structured result data when present."""
    result = await client.call_tool(name, arguments or {})
    if hasattr(result, "data"):
        return result.data
    return result
