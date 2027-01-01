"""Structured MCP tool error codes."""

from __future__ import annotations

from enum import StrEnum

from fastmcp.exceptions import AuthorizationError, ToolError


class McpErrorCode(StrEnum):
    UNAUTHENTICATED = "unauthenticated"
    TOOL_NOT_ALLOWED = "tool_not_allowed"
    RUN_CALL_LIMIT = "run_call_limit"
    RATE_LIMITED = "rate_limited"
    VALIDATION = "validation"
    NOT_FOUND = "not_found"
    INTERNAL = "internal"
    OUTPUT_TOO_LARGE = "output_too_large"


def tool_error(code: McpErrorCode, message: str) -> ToolError:
    return ToolError(f"{code.value}: {message}")


def auth_error(code: McpErrorCode, message: str) -> AuthorizationError:
    return AuthorizationError(f"{code.value}: {message}")
