"""In-process MCP tool usage metrics for health reporting."""

from __future__ import annotations

import math
from collections import defaultdict, deque
from dataclasses import dataclass, field
from threading import Lock

_MAX_LATENCY_SAMPLES = 256


@dataclass
class ToolUsageStats:
    success_count: int = 0
    error_count: int = 0
    last_success_at: float | None = None
    last_error_at: float | None = None
    last_error_message: str | None = None
    latencies_ms: deque[float] = field(default_factory=lambda: deque(maxlen=_MAX_LATENCY_SAMPLES))

    def record_success(self, *, latency_ms: float, now: float) -> None:
        self.success_count += 1
        self.last_success_at = now
        self.latencies_ms.append(latency_ms)

    def record_error(self, *, message: str, now: float) -> None:
        self.error_count += 1
        self.last_error_at = now
        self.last_error_message = message[:240]

    def p95_latency_ms(self) -> float | None:
        if not self.latencies_ms:
            return None
        ordered = sorted(self.latencies_ms)
        index = max(0, math.ceil(0.95 * len(ordered)) - 1)
        return round(ordered[index], 2)


_lock = Lock()
_by_tool: dict[str, ToolUsageStats] = defaultdict(ToolUsageStats)


def reset_mcp_usage_for_tests() -> None:
    with _lock:
        _by_tool.clear()


def record_tool_success(tool_name: str, *, latency_ms: float, now: float) -> None:
    with _lock:
        _by_tool[tool_name].record_success(latency_ms=latency_ms, now=now)


def record_tool_error(tool_name: str, *, message: str, now: float) -> None:
    with _lock:
        _by_tool[tool_name].record_error(message=message, now=now)


def snapshot_tool_usage() -> dict[str, dict[str, object]]:
    with _lock:
        items = dict(_by_tool)
    payload: dict[str, dict[str, object]] = {}
    for name, stats in sorted(items.items()):
        payload[name] = {
            "success_count": stats.success_count,
            "error_count": stats.error_count,
            "last_success_at": stats.last_success_at,
            "last_error_at": stats.last_error_at,
            "last_error_message": stats.last_error_message,
            "p95_latency_ms": stats.p95_latency_ms(),
        }
    return payload
