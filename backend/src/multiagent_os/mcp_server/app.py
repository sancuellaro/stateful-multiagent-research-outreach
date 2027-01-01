"""Construct the tenant-isolated FastMCP server."""

from __future__ import annotations

from functools import lru_cache

from fastmcp import FastMCP
from fastmcp.server.auth import JWTVerifier

from multiagent_os.core.config import get_settings
from multiagent_os.mcp_server.constants import MCP_AUDIENCE
from multiagent_os.mcp_server.middleware import McpSecurityMiddleware
from multiagent_os.mcp_server.tools import register_tools


@lru_cache(maxsize=1)
def create_mcp_server() -> FastMCP:
    settings = get_settings()
    verifier = JWTVerifier(
        public_key=settings.service_token_secret,
        algorithm="HS256",
        issuer=settings.jwt_issuer,
        audience=MCP_AUDIENCE,
    )
    mcp = FastMCP(
        name="multiagent-os-mcp",
        instructions=(
            "Read-only tenant tools for agent workers. "
            "Tenant scope is bound to the service JWT; never pass workspace_id or user_id."
        ),
        auth=verifier,
        middleware=[McpSecurityMiddleware()],
    )
    register_tools(mcp)
    return mcp
