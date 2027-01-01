"""MCP tool JSON-schema contract snapshot (review changes explicitly)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from multiagent_os.core.config import get_settings
from multiagent_os.mcp_server.app import create_mcp_server
from multiagent_os.mcp_server.health import build_mcp_health_payload

_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mcp" / "tool_schemas.json"


@pytest.mark.mcp
async def test_mcp_tool_schema_snapshot_matches_fixture() -> None:
    get_settings.cache_clear()
    create_mcp_server.cache_clear()
    mcp = create_mcp_server()
    payload = await build_mcp_health_payload(mcp)
    live = {"schema_hash": payload["schema_hash"], "tools": payload["tools"]}
    expected = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    assert live["schema_hash"] == expected["schema_hash"], (
        "MCP tool schemas changed; update tests/fixtures/mcp/tool_schemas.json after review"
    )
    assert live["tools"] == expected["tools"]


def test_mcp_schema_fixture_is_valid_json() -> None:
    data = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    assert "schema_hash" in data
    assert isinstance(data["tools"], list)
    assert len(data["tools"]) >= 1
