"""Admin-only routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from multiagent_os.auth.dependencies import AdminUser, DbSession, verify_csrf
from multiagent_os.auth.service import create_signup_invite

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/ping")
async def admin_ping(_admin: AdminUser) -> dict[str, str]:
    return {"status": "admin-ok"}


@router.post("/invites", dependencies=[Depends(verify_csrf)])
async def create_invite(admin: AdminUser, session: DbSession) -> dict[str, str]:
    code = await create_signup_invite(session, created_by=admin)
    return {"invite_code": code}
