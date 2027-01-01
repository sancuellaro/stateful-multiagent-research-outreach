"""MCP middleware: tool allowlist, per-run limits, audit."""

from __future__ import annotations

import hashlib
import json
import time
from collections import defaultdict
from typing import Any

import mcp_types as mt
import structlog
from fastmcp.exceptions import AuthorizationError
from fastmcp.server.dependencies import get_access_token
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools.base import ToolResult

from multiagent_os.core.config import get_settings
from multiagent_os.mcp_server.context import ToolContext
from multiagent_os.mcp_server.errors import McpErrorCode, auth_error
from multiagent_os.mcp_server.usage import record_tool_error, record_tool_success

logger = structlog.get_logger(__name__)

# Per-process counters keyed by run_id (stateless HTTP: scope is the JWT run_id claim).
_run_totals: dict[str, int] = defaultdict(int)
_run_window: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))


def reset_mcp_limits_for_tests() -> None:
    """Clear in-process limiter state (tests only)."""
    _run_totals.clear()
    _run_window.clear()


def _hash_args(arguments: dict[str, Any] | None) -> str:
    if not arguments:
        return "empty"
    redacted = {
        key: ("<redacted>" if isinstance(value, str) and len(value) > 120 else value)
        for key, value in arguments.items()
    }
    digest = hashlib.sha256(
        json.dumps(redacted, sort_keys=True, default=str).encode("utf-8"),
    ).hexdigest()
    return digest[:16]


def _truncate_tool_result(result: ToolResult, max_bytes: int) -> ToolResult:
    serialized = result.model_dump_json()
    if len(serialized.encode("utf-8")) <= max_bytes:
        return result
    text = f"output truncated ({len(serialized)} bytes > {max_bytes})"
    return ToolResult(content=[mt.TextContent(type="text", text=text)], is_error=True)


class McpSecurityMiddleware(Middleware):
    """Authorize tool calls from JWT claims and enforce per-run limits."""

    async def on_call_tool(
        self,
        context: MiddlewareContext[mt.CallToolRequestParams],
        call_next: CallNext[mt.CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        cfg = get_settings()
        token = get_access_token()
        if token is None:
            raise auth_error(McpErrorCode.UNAUTHENTICATED, "Authentication required")

        tool_ctx = ToolContext.from_claims(token.claims)
        tool_name = context.message.name
        if tool_name not in tool_ctx.allowed_tools:
            raise auth_error(
                McpErrorCode.TOOL_NOT_ALLOWED,
                f"Tool {tool_name!r} is not allowed for this run",
            )

        run_key = str(tool_ctx.run_id)
        _run_totals[run_key] += 1
        if _run_totals[run_key] > cfg.mcp_max_calls_per_run:
            raise AuthorizationError(
                f"{McpErrorCode.RUN_CALL_LIMIT}: exceeded per-run tool call limit",
            )

        count, window_start = _run_window[run_key]
        now = time.monotonic()
        if now - window_start > 60.0:
            _run_window[run_key] = (1, now)
        else:
            count += 1
            _run_window[run_key] = (count, window_start)
            if count > cfg.mcp_rate_limit_per_minute:
                raise AuthorizationError(
                    f"{McpErrorCode.RATE_LIMITED}: rate limit exceeded",
                )

        arg_hash = _hash_args(context.message.arguments)
        logger.info(
            "mcp.tool.call",
            tool=tool_name,
            workspace_id=str(tool_ctx.workspace_id),
            user_id=str(tool_ctx.user_id),
            run_id=run_key,
            agent=tool_ctx.agent,
            args_hash=arg_hash,
        )

        started = time.monotonic()
        try:
            result = await call_next(context)
        except Exception as exc:
            record_tool_error(
                tool_name,
                message=str(exc),
                now=time.monotonic(),
            )
            raise
        latency_ms = (time.monotonic() - started) * 1000.0
        if result.is_error:
            record_tool_error(
                tool_name,
                message=_tool_result_text(result),
                now=time.monotonic(),
            )
        else:
            record_tool_success(tool_name, latency_ms=latency_ms, now=time.monotonic())
        return _truncate_tool_result(result, cfg.mcp_output_max_bytes)


def _tool_result_text(result: ToolResult) -> str:
    parts: list[str] = []
    for block in result.content:
        text = getattr(block, "text", None)
        if text:
            parts.append(str(text))
    return " ".join(parts) or "tool_error"
