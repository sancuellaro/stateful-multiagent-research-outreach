"""Short-lived service JWTs for the MCP worker (aud=mcp)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from multiagent_os.core.config import Settings, get_settings
from multiagent_os.mcp_server.constants import MCP_AUDIENCE

_ALGORITHM = "HS256"
_MAX_TTL_MINUTES = 5


def mint_mcp_service_token(
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    run_id: uuid.UUID,
    agent: str,
    allowed_tools: list[str],
    settings: Settings | None = None,
    ttl_minutes: int = 5,
) -> str:
    """Mint a service JWT for MCP tool calls (worker-only)."""
    cfg = settings or get_settings()
    bounded_ttl = min(max(ttl_minutes, 1), _MAX_TTL_MINUTES)
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=bounded_ttl)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "workspace_id": str(workspace_id),
        "user_id": str(user_id),
        "run_id": str(run_id),
        "agent": agent,
        "allowed_tools": allowed_tools,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "iss": cfg.jwt_issuer,
        "aud": MCP_AUDIENCE,
    }
    return jwt.encode(payload, cfg.service_token_secret, algorithm=_ALGORITHM)
