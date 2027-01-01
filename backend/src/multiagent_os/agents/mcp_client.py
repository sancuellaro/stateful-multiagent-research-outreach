"""Thin FastMCP client wrapper for agent workers."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any

from fastmcp import Client
from fastmcp.client.transports.http import StreamableHttpTransport

from multiagent_os.core.config import get_settings
from multiagent_os.mcp_server.tokens import mint_mcp_service_token

_TENANT_ARGUMENT_KEYS = frozenset({"workspace_id", "user_id"})


class McpTransportError(RuntimeError):
    """MCP HTTP call failed. Callers must not fall back to in-process tools."""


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


def _jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return _jsonable(value.model_dump(mode="json"))
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if hasattr(value, "__dict__") and not isinstance(value, type):
        public = {key: item for key, item in vars(value).items() if not str(key).startswith("_")}
        if public:
            return _jsonable(public)
    return value


def tool_payload(data: Any) -> dict[str, Any]:
    """Normalize a tool result to a JSON object. MCP output stays untrusted data."""
    converted = _jsonable(data)
    if isinstance(converted, dict):
        return converted
    msg = "mcp transport returned a non-object tool result"
    raise McpTransportError(msg)


async def call_mcp_tool(
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    run_id: uuid.UUID,
    agent: str,
    allowed_tools: Sequence[str],
    tool: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    """Call one MCP tool over HTTP with a tenant-scoped service token."""
    settings = get_settings()
    url = settings.mcp_http_url.strip()
    if not url:
        msg = "mcp transport unavailable: MCP_HTTP_URL is not set"
        raise McpTransportError(msg)
    token = mint_mcp_service_token(
        workspace_id=workspace_id,
        user_id=user_id,
        run_id=run_id,
        agent=agent,
        allowed_tools=list(allowed_tools),
    )
    safe_arguments = {
        key: value for key, value in arguments.items() if key not in _TENANT_ARGUMENT_KEYS
    }
    try:
        async with mcp_client_session(
            base_url=url,
            bearer_token=token,
            timeout=float(settings.mcp_tool_timeout_seconds),
        ) as client:
            data = await call_tool(client, tool, safe_arguments)
    except McpTransportError:
        raise
    except Exception as exc:
        msg = f"mcp transport unavailable: {type(exc).__name__}"
        raise McpTransportError(msg) from exc
    return tool_payload(data)
