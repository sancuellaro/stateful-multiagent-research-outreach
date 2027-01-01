"""Tool transport selection: in-process for tests, MCP HTTP otherwise."""

from __future__ import annotations

import uuid

import pytest

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.intake_research.tools import (
    McpHttpToolPort,
    McpServicesToolPort,
    default_tool_port,
)
from multiagent_os.agents.mcp_client import McpTransportError
from multiagent_os.agents.outreach.tools import (
    McpHttpOutreachToolPort,
    McpOutreachToolPort,
    default_outreach_tool_port,
)
from multiagent_os.core.config import get_settings
from multiagent_os.mcp_server import services


def _context() -> ResearchRunContext:
    return ResearchRunContext(
        workspace_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
    )


def test_default_ports_stay_in_process_for_unit_tests() -> None:
    ctx = _context()
    assert isinstance(default_tool_port(ctx), McpServicesToolPort)
    assert isinstance(default_outreach_tool_port(ctx), McpOutreachToolPort)


def test_mcp_transport_selects_http_ports(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOOL_TRANSPORT", "mcp")
    monkeypatch.setenv("MCP_HTTP_URL", "http://mcp:8766/mcp")
    get_settings.cache_clear()
    ctx = _context()
    assert isinstance(default_tool_port(ctx), McpHttpToolPort)
    assert isinstance(default_outreach_tool_port(ctx), McpHttpOutreachToolPort)


def test_production_rejects_inprocess_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOOL_TRANSPORT", "inprocess")
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    with pytest.raises(McpTransportError, match="inprocess tool transport"):
        default_tool_port(_context())


@pytest.mark.asyncio
async def test_mcp_down_fails_without_calling_inprocess_services(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TOOL_TRANSPORT", "mcp")
    monkeypatch.setenv("MCP_HTTP_URL", "http://127.0.0.1:1/mcp")
    get_settings.cache_clear()

    async def _should_not_run(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("in-process MCP services must not run when transport is mcp")

    monkeypatch.setattr(services, "fetch_public_page", _should_not_run)
    port = default_tool_port(_context())
    with pytest.raises(McpTransportError, match="mcp transport unavailable"):
        await port.call("fetch_public_page", {"url": "https://example.com"})


@pytest.mark.asyncio
async def test_http_port_rejects_tool_outside_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOOL_TRANSPORT", "mcp")
    monkeypatch.setenv("MCP_HTTP_URL", "http://127.0.0.1:1/mcp")
    get_settings.cache_clear()
    port = default_tool_port(_context())
    with pytest.raises(ValueError, match="not allowed"):
        await port.call("save_outreach_draft", {"body": "no"})
