"""Tool calls and interrupts on traces (eval trajectory assertions)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from multiagent_os.observability.client import ensure_langfuse_client, langfuse_enabled


def _args_hash(arguments: dict[str, Any]) -> str:
    payload = json.dumps(arguments, sort_keys=True, default=str).encode()
    return hashlib.sha256(payload).hexdigest()[:16]


def record_tool_trajectory(
    *,
    agent: str,
    node: str,
    tool: str,
    arguments: dict[str, Any] | None,
    status: str,
    attempt: int = 1,
) -> None:
    client = ensure_langfuse_client()
    if client is None:
        return
    meta = {
        "agent": agent,
        "agent_node": node,
        "tool_name": tool,
        "args_hash": _args_hash(arguments or {}),
        "status": status,
        "retries": str(max(0, attempt - 1)),
        "trajectory_kind": "tool_call",
    }
    try:
        client.create_event(name=f"tool:{tool}", metadata=meta)
    except (OSError, RuntimeError, TypeError, ValueError):
        return


def record_interrupt_trajectory(
    *,
    agent: str,
    node: str,
    interrupt_type: str,
    detail: str | None = None,
) -> None:
    client = ensure_langfuse_client()
    if client is None:
        return
    meta = {
        "agent": agent,
        "agent_node": node,
        "interrupt_type": interrupt_type,
        "trajectory_kind": "interrupt",
    }
    if detail:
        meta["detail"] = detail[:256]
    try:
        client.create_event(name=f"interrupt:{interrupt_type}", metadata=meta)
    except (OSError, RuntimeError, TypeError, ValueError):
        return


@contextmanager
def node_execution_observation(agent_name: str, node_name: str) -> Iterator[None]:
    if not langfuse_enabled():
        yield
        return
    client = ensure_langfuse_client()
    if client is None:
        yield
        return
    try:
        with client.start_as_current_observation(
            as_type="span",
            name=f"{agent_name}:{node_name}",
            metadata={
                "agent": agent_name,
                "agent_node": node_name,
            },
        ):
            yield
    except (OSError, RuntimeError, TypeError, ValueError):
        yield
