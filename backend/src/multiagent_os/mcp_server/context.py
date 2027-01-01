"""Server-side tool context derived from verified JWT claims."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from fastmcp.server.dependencies import get_access_token

from multiagent_os.mcp_server.constants import (
    CLAIM_AGENT,
    CLAIM_ALLOWED_TOOLS,
    CLAIM_RUN_ID,
    CLAIM_USER_ID,
    CLAIM_WORKSPACE_ID,
)
from multiagent_os.mcp_server.errors import McpErrorCode, auth_error


@dataclass(frozen=True, slots=True)
class ToolContext:
    workspace_id: uuid.UUID
    user_id: uuid.UUID
    run_id: uuid.UUID
    agent: str
    allowed_tools: frozenset[str]

    @classmethod
    def from_claims(cls, claims: dict[str, Any]) -> ToolContext:
        try:
            workspace_id = uuid.UUID(str(claims[CLAIM_WORKSPACE_ID]))
            user_id = uuid.UUID(str(claims[CLAIM_USER_ID]))
            run_id = uuid.UUID(str(claims[CLAIM_RUN_ID]))
            agent = str(claims[CLAIM_AGENT])
            raw_tools = claims[CLAIM_ALLOWED_TOOLS]
            if not isinstance(raw_tools, list) or not raw_tools:
                raise ValueError("allowed_tools")
            allowed_tools = frozenset(str(name) for name in raw_tools)
        except (KeyError, TypeError, ValueError) as exc:
            raise auth_error(
                McpErrorCode.VALIDATION,
                "Service token is missing required MCP claims",
            ) from exc
        return cls(
            workspace_id=workspace_id,
            user_id=user_id,
            run_id=run_id,
            agent=agent,
            allowed_tools=allowed_tools,
        )


def require_tool_context() -> ToolContext:
    token = get_access_token()
    if token is None:
        raise auth_error(McpErrorCode.UNAUTHENTICATED, "Missing bearer token")
    return ToolContext.from_claims(token.claims)
