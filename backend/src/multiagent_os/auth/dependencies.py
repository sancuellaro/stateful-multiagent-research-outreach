"""FastAPI auth dependencies."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from jwt import PyJWTError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.auth.cookies import ACCESS_COOKIE
from multiagent_os.auth.csrf import assert_csrf_if_unsafe
from multiagent_os.auth.tokens import decode_access_token
from multiagent_os.core.request_context import bind_identity
from multiagent_os.db.models import Membership, User
from multiagent_os.db.rls import TENANT_CONTEXT_SETTING
from multiagent_os.db.session import get_request_session


@dataclass(frozen=True)
class AuthContext:
    user: User
    workspace_id: uuid.UUID


async def get_db_session() -> AsyncIterator[AsyncSession]:
    async for session in get_request_session():
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db_session)]


async def verify_csrf(request: Request) -> None:
    assert_csrf_if_unsafe(request)


async def current_user(request: Request, session: DbSession) -> User:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        payload = decode_access_token(token)
    except PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated"
        ) from exc
    user_id = uuid.UUID(payload["sub"])
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    if user.status == "suspended":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account suspended")
    wid_claim = payload.get("wid")
    if wid_claim:
        membership = await session.scalar(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.workspace_id == uuid.UUID(wid_claim),
            )
        )
        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated"
            )
    bind_identity(user_id=str(user.id))
    if wid_claim:
        bind_identity(workspace_id=wid_claim)
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def current_workspace(request: Request, session: DbSession, user: CurrentUser) -> AuthContext:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    payload = decode_access_token(token)
    workspace_id = uuid.UUID(payload["wid"])
    membership = await session.scalar(
        select(Membership).where(
            Membership.user_id == user.id,
            Membership.workspace_id == workspace_id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    bind_identity(user_id=str(user.id), workspace_id=str(workspace_id))
    return AuthContext(user=user, workspace_id=workspace_id)


CurrentWorkspace = Annotated[AuthContext, Depends(current_workspace)]


async def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")
    return user


AdminUser = Annotated[User, Depends(require_admin)]


async def bind_tenant_context(ctx: CurrentWorkspace, session: DbSession) -> AuthContext:
    await session.execute(
        text("SELECT set_config(:key, :value, true)"),
        {"key": TENANT_CONTEXT_SETTING, "value": str(ctx.workspace_id)},
    )
    return ctx


TenantContext = Annotated[AuthContext, Depends(bind_tenant_context)]
