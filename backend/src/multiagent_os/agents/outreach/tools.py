"""Outreach MCP tool port (save_outreach_draft only)."""

from __future__ import annotations

from typing import Any, Protocol

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.outreach.schemas import ALLOWED_OUTREACH_TOOLS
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


def default_outreach_tool_port(ctx: ResearchRunContext) -> OutreachToolPort:
    if ctx.outreach_tool_port is not None:
        return ctx.outreach_tool_port
    return McpOutreachToolPort(ctx)


__all__ = ["RecordingOutreachToolPort", "default_outreach_tool_port"]
