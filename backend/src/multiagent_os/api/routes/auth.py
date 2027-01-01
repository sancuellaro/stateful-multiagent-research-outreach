"""Authentication HTTP routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from multiagent_os.api.schemas.auth import LoginRequest, MeResponse, RegisterRequest, UserResponse
from multiagent_os.auth.cookies import REFRESH_COOKIE, clear_auth_cookies, set_auth_cookies
from multiagent_os.auth.csrf import CSRF_COOKIE_NAME
from multiagent_os.auth.dependencies import (
    CurrentWorkspace,
    DbSession,
    verify_csrf,
)
from multiagent_os.auth.service import (
    RefreshReuseError,
    login_user,
    register_user,
    revoke_refresh_token,
    rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_response(user: object) -> UserResponse:
    from multiagent_os.db.models import User

    assert isinstance(user, User)
    return UserResponse(id=str(user.id), email=user.email, role=user.role, status=user.status)


@router.post("/register", dependencies=[Depends(verify_csrf)])
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    session: DbSession,
) -> MeResponse:
    auth = await register_user(
        session,
        email=body.email,
        password=body.password,
        invite_code=body.invite_code,
    )
    csrf = request.cookies.get(CSRF_COOKIE_NAME)
    set_auth_cookies(
        response,
        access_token=auth.access_token,
        refresh_token=auth.refresh_raw,
        csrf_token=csrf,
    )
    return MeResponse(user=_user_response(auth.user), workspace_id=str(auth.workspace_id))


@router.post("/login", dependencies=[Depends(verify_csrf)])
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: DbSession,
) -> MeResponse:
    auth = await login_user(session, email=body.email, password=body.password)
    csrf = request.cookies.get(CSRF_COOKIE_NAME)
    set_auth_cookies(
        response,
        access_token=auth.access_token,
        refresh_token=auth.refresh_raw,
        csrf_token=csrf,
    )
    return MeResponse(user=_user_response(auth.user), workspace_id=str(auth.workspace_id))


@router.post("/refresh", dependencies=[Depends(verify_csrf)])
async def refresh(request: Request, response: Response, session: DbSession) -> MeResponse:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    try:
        auth = await rotate_refresh_token(session, raw_refresh=raw)
    except RefreshReuseError as exc:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session"
        ) from exc
    csrf = request.cookies.get(CSRF_COOKIE_NAME)
    set_auth_cookies(
        response,
        access_token=auth.access_token,
        refresh_token=auth.refresh_raw,
        csrf_token=csrf,
    )
    return MeResponse(user=_user_response(auth.user), workspace_id=str(auth.workspace_id))


@router.post("/logout", dependencies=[Depends(verify_csrf)])
async def logout(request: Request, response: Response, session: DbSession) -> dict[str, str]:
    await revoke_refresh_token(session, request.cookies.get(REFRESH_COOKIE))
    clear_auth_cookies(response)
    return {"status": "ok"}


@router.get("/me")
async def me(ctx: CurrentWorkspace) -> MeResponse:
    return MeResponse(user=_user_response(ctx.user), workspace_id=str(ctx.workspace_id))
