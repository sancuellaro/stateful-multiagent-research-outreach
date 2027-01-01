"""MCP health payload (tools, schema hash, usage)."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from fastmcp import FastMCP

from multiagent_os.mcp_server.constants import ALL_TOOLS
from multiagent_os.mcp_server.usage import snapshot_tool_usage


def _normalize_tool(tool: Any) -> dict[str, object]:
    annotations = tool.annotations
    ann_payload: object | None
    if annotations is None:
        ann_payload = None
    elif hasattr(annotations, "model_dump"):
        ann_payload = annotations.model_dump(mode="json", exclude_none=True)
    else:
        ann_payload = annotations
    return {
        "name": tool.name,
        "description": tool.description,
        "parameters": tool.parameters,
        "output_schema": tool.output_schema,
        "annotations": ann_payload,
    }


async def build_mcp_health_payload(mcp: FastMCP) -> dict[str, object]:
    listed = await mcp.list_tools()
    by_name: dict[str, dict[str, object]] = {}
    for tool in listed:
        normalized = _normalize_tool(tool)
        name = normalized.get("name")
        if isinstance(name, str):
            by_name[name] = normalized
    tools_payload = [by_name[name] for name in sorted(by_name) if name in ALL_TOOLS]
    missing = sorted(set(ALL_TOOLS) - set(by_name))
    if missing:
        msg = f"MCP tools missing registration: {missing}"
        raise RuntimeError(msg)

    canonical = json.dumps(tools_payload, sort_keys=True, separators=(",", ":"))
    schema_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    usage = snapshot_tool_usage()
    tool_health: dict[str, object] = {}
    for name in sorted(ALL_TOOLS):
        tool_health[name] = {
            "registered": True,
            **usage.get(name, {}),
        }

    return {
        "status": "ok",
        "tool_count": len(ALL_TOOLS),
        "schema_hash": schema_hash,
        "tools": tools_payload,
        "tool_usage": tool_health,
    }
