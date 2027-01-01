"""Internal routes for operators (admin console)."""

from __future__ import annotations

from fastapi import APIRouter

from multiagent_os.auth.dependencies import AdminUser
from multiagent_os.mcp_server.app import create_mcp_server
from multiagent_os.mcp_server.health import build_mcp_health_payload

router = APIRouter(prefix="/internal", tags=["internal"])


@router.get("/mcp/health")
async def mcp_health(_admin: AdminUser) -> dict[str, object]:
    mcp = create_mcp_server()
    return await build_mcp_health_payload(mcp)
