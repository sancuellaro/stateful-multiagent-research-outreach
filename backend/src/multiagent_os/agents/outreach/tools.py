"""Outreach MCP tool port (save_outreach_draft only)."""

from __future__ import annotations

from typing import Any, Protocol

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.mcp_client import McpTransportError, call_mcp_tool
from multiagent_os.agents.outreach.schemas import ALLOWED_OUTREACH_TOOLS
from multiagent_os.core.config import get_settings
from multiagent_os.mcp_server import services
from multiagent_os.mcp_server.context import ToolContext


class OutreachToolPort(Protocol):
    async def save_draft(self, arguments: dict[str, Any]) -> dict[str, Any]: ...


class McpOutreachToolPort:
    def __init__(self, ctx: ResearchRunContext) -> None:
        self._tool_ctx = ToolContext(
            workspace_id=ctx.workspace_id,
            user_id=ctx.user_id,
            run_id=ctx.run_id,
            agent="outreach",
            allowed_tools=frozenset(ALLOWED_OUTREACH_TOOLS),
        )

    async def save_draft(self, arguments: dict[str, Any]) -> dict[str, Any]:
        out = await services.save_outreach_draft(self._tool_ctx, **arguments)
        return out.model_dump(mode="json")


class RecordingOutreachToolPort:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def save_draft(self, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(dict(arguments))
        return {"draft_id": f"draft-{len(self.calls)}"}


class McpHttpOutreachToolPort:
    """Saves an outreach draft through the MCP HTTP server."""

    def __init__(self, ctx: ResearchRunContext) -> None:
        self._ctx = ctx

    async def save_draft(self, arguments: dict[str, Any]) -> dict[str, Any]:
        return await call_mcp_tool(
            workspace_id=self._ctx.workspace_id,
            user_id=self._ctx.user_id,
            run_id=self._ctx.run_id,
            agent="outreach",
            allowed_tools=sorted(ALLOWED_OUTREACH_TOOLS),
            tool="save_outreach_draft",
            arguments=arguments,
        )


def default_outreach_tool_port(ctx: ResearchRunContext) -> OutreachToolPort:
    if ctx.outreach_tool_port is not None:
        return ctx.outreach_tool_port
    settings = get_settings()
    if settings.tool_transport == "inprocess":
        if settings.app_env == "production":
            msg = "inprocess tool transport is not allowed when APP_ENV=production"
            raise McpTransportError(msg)
        return McpOutreachToolPort(ctx)
    return McpHttpOutreachToolPort(ctx)


__all__ = ["RecordingOutreachToolPort", "default_outreach_tool_port"]
