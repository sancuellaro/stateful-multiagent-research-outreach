"""Read-only research tools (MCP-equivalent, tenant-scoped)."""

from __future__ import annotations

from typing import Any, Protocol

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.intake_research.schemas import ALLOWED_INTAKE_TOOLS
from multiagent_os.agents.mcp_client import McpTransportError, call_mcp_tool
from multiagent_os.core.config import get_settings
from multiagent_os.mcp_server import services
from multiagent_os.mcp_server.context import ToolContext


class ResearchToolPort(Protocol):
    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


class McpServicesToolPort:
    """Delegates to MCP service functions with a ToolContext from the run."""

    def __init__(self, ctx: ResearchRunContext) -> None:
        self._tool_ctx = ToolContext(
            workspace_id=ctx.workspace_id,
            user_id=ctx.user_id,
            run_id=ctx.run_id,
            agent="intake_research",
            allowed_tools=frozenset(ALLOWED_INTAKE_TOOLS),
        )

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool not in ALLOWED_INTAKE_TOOLS:
            msg = f"tool {tool!r} not allowed"
            raise ValueError(msg)
        if tool == "fetch_public_page":
            page = await services.fetch_public_page(self._tool_ctx, url=str(arguments["url"]))
            return page.model_dump(mode="json")
        if tool == "research_company":
            urls = arguments.get("urls") or []
            company = await services.research_company_tool(
                self._tool_ctx,
                company_name=str(arguments["company_name"]),
                urls=list(urls),
                use_search=bool(arguments.get("use_search", False)),
                refresh=bool(arguments.get("refresh", False)),
            )
            return company.model_dump(mode="json")
        if tool == "search_my_knowledge":
            knowledge = await services.search_my_knowledge(
                self._tool_ctx,
                query=str(arguments["query"]),
                k=int(arguments.get("k", 5)),
            )
            return knowledge.model_dump(mode="json")
        raise ValueError(f"unknown tool {tool!r}")


class RecordingToolPort:
    """Test double that records calls and returns scripted payloads."""

    def __init__(self, responses: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self._responses = responses or {}

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool not in ALLOWED_INTAKE_TOOLS:
            msg = f"tool {tool!r} not allowed"
            raise ValueError(msg)
        self.calls.append((tool, dict(arguments)))
        queue = self._responses.get(tool, [{"status": "ok"}])
        return queue[min(len(self.calls) - 1, len(queue) - 1)]


class McpHttpToolPort:
    """Calls intake tools through the MCP HTTP server with a service JWT."""

    def __init__(self, ctx: ResearchRunContext) -> None:
        self._ctx = ctx

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool not in ALLOWED_INTAKE_TOOLS:
            msg = f"tool {tool!r} not allowed"
            raise ValueError(msg)
        return await call_mcp_tool(
            workspace_id=self._ctx.workspace_id,
            user_id=self._ctx.user_id,
            run_id=self._ctx.run_id,
            agent="intake_research",
            allowed_tools=sorted(ALLOWED_INTAKE_TOOLS),
            tool=tool,
            arguments=arguments,
        )


def default_tool_port(ctx: ResearchRunContext) -> ResearchToolPort:
    if ctx.tool_port is not None:
        return ctx.tool_port
    settings = get_settings()
    if settings.tool_transport == "inprocess":
        if settings.app_env == "production":
            msg = "inprocess tool transport is not allowed when APP_ENV=production"
            raise McpTransportError(msg)
        return McpServicesToolPort(ctx)
    return McpHttpToolPort(ctx)
