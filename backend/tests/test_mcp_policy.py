"""Policy checks for MCP tools (no auto-send, tenant-only writes)."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from multiagent_os.mcp_server import services as mcp_services
from multiagent_os.mcp_server import tools as mcp_tools
from multiagent_os.mcp_server.constants import ALL_TOOLS

_FORBIDDEN_SOURCE_PATTERNS: tuple[str, ...] = (
    "smtplib",
    "send_email",
    "send_mail",
    "sendgrid",
    "mailgun",
    "requests.post(",
    "httpx.post(",
    "aiohttp.ClientSession",
    "urllib.request.urlopen",
    "subprocess.",
    "os.system(",
)

_ALLOWLIST_PREFIXES = (
    "core/safe_fetch.py",
    "research/",
    "discovery/providers/",
)


@pytest.mark.mcp
def test_all_tools_registered_on_mcp_server() -> None:
    import asyncio

    from multiagent_os.core.config import get_settings
    from multiagent_os.mcp_server.app import create_mcp_server

    get_settings.cache_clear()
    create_mcp_server.cache_clear()
    mcp = create_mcp_server()
    names = {tool.name for tool in asyncio.run(mcp.list_tools())}
    assert names >= ALL_TOOLS


@pytest.mark.mcp
def test_tool_handlers_never_accept_workspace_id() -> None:
    handlers = {
        mcp_tools.search_my_knowledge_tool,
        mcp_tools.get_verified_evidence_tool,
        mcp_tools.fetch_public_page_tool,
        mcp_tools.discover_jobs_tool,
        mcp_tools.ingest_job_tool,
        mcp_tools.research_company_tool,
        mcp_tools.add_url_to_knowledge_tool,
        mcp_tools.save_outreach_draft_tool,
    }
    for handler in handlers:
        sig = inspect.signature(handler)
        assert "workspace_id" not in sig.parameters, (
            f"{handler.__name__} must not take workspace_id"
        )


@pytest.mark.mcp
def test_mcp_services_layer_avoids_forbidden_side_effect_apis() -> None:
    root = Path(mcp_services.__file__).resolve().parent.parent
    targets = [
        root / "mcp_server" / "services.py",
        root / "mcp_server" / "tools.py",
    ]
    for path in targets:
        source = path.read_text(encoding="utf-8")
        for pattern in _FORBIDDEN_SOURCE_PATTERNS:
            assert pattern not in source, f"{path.name} must not reference {pattern!r}"


@pytest.mark.mcp
def test_outbound_http_stays_in_allowlisted_modules() -> None:
    repo = Path(mcp_services.__file__).resolve().parents[3]
    backend_src = repo / "src" / "multiagent_os"
    offenders: list[str] = []
    for path in backend_src.rglob("*.py"):
        rel = path.relative_to(backend_src).as_posix()
        if rel.startswith("mcp_server/"):
            continue
        if any(rel.startswith(allowed) for allowed in _ALLOWLIST_PREFIXES):
            continue
        text = path.read_text(encoding="utf-8")
        if "httpx.post(" in text or "requests.post(" in text:
            offenders.append(rel)
    assert offenders == [], f"Unexpected POST helpers outside allowlist: {offenders}"
