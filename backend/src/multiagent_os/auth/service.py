"""Auth domain operations (registration, login, refresh rotation)."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.auth.passwords import hash_password, is_strong_password, verify_password
from multiagent_os.auth.throttle import (
    is_login_throttled,
    record_failed_login,
    reset_login_attempts,
)
from multiagent_os.auth.tokens import (
    hash_opaque_token,
    new_family_id,
    new_opaque_token,
    refresh_expires_at,
)
from multiagent_os.core.config import Settings, get_settings
from multiagent_os.db.models import Invite, Membership, RefreshToken, User, Workspace
from multiagent_os.db.rls import TENANT_CONTEXT_SETTING

_INVALID_CREDENTIALS = "Invalid email or password"


@dataclass(frozen=True)
class AuthSession:
    user: User
    workspace_id: uuid.UUID
    access_token: str
    refresh_raw: str


def _slugify(email: str) -> str:
    local = email.split("@", maxsplit=1)[0].lower()
    safe = re.sub(r"[^a-z0-9]+", "-", local).strip("-") or "user"
    return f"{safe}-{uuid.uuid4().hex[:8]}"


async def _primary_membership(session: AsyncSession, user_id: uuid.UUID) -> Membership | None:
    result = await session.scalars(
        select(Membership)
        .where(Membership.user_id == user_id)
        .order_by(Membership.created_at.asc())
        .limit(1)
    )
    return result.first()


async def _consume_signup_invite(session: AsyncSession, code: str) -> None:
    code_hash = hash_opaque_token(code)
    now = datetime.now(UTC)
    invite = await session.scalar(
        select(Invite).where(
            Invite.token_hash == code_hash,
            Invite.invite_kind == "signup",
            Invite.used_at.is_(None),
            Invite.expires_at > now,
        )
    )
    if invite is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid invite code")
    invite.used_at = now


async def register_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    invite_code: str | None,
    settings: Settings | None = None,
) -> AuthSession:
    cfg = settings or get_settings()
    if cfg.signup_mode == "closed":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Registration is closed")
    if not is_strong_password(password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password does not meet strength requirements",
        )
    if cfg.signup_mode == "invite":
        if not invite_code:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Invite code required"
            )
        await _consume_signup_invite(session, invite_code)
    email_norm = email.strip().lower()
    existing = await session.scalar(select(User).where(User.email == email_norm))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    user = User(
        email=email_norm, password_hash=hash_password(password), role="user", status="active"
    )
    session.add(user)
    await session.flush()
    workspace_id = uuid.uuid4()
    await session.execute(
        text("SELECT set_config(:key, :value, true)"),
        {"key": TENANT_CONTEXT_SETTING, "value": str(workspace_id)},
    )
    workspace = Workspace(
        id=workspace_id,
        name=f"{email_norm} workspace",
        slug=_slugify(email_norm),
    )
    session.add(workspace)
    await session.flush()
    session.add(
        Membership(user_id=user.id, workspace_id=workspace.id, member_role="owner"),
    )
    return await _issue_session(session, user=user, workspace_id=workspace.id, cfg=cfg)


async def login_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    settings: Settings | None = None,
) -> AuthSession:
    cfg = settings or get_settings()
    email_norm = email.strip().lower()
    if is_login_throttled(email_norm):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=_INVALID_CREDENTIALS
        )
    user = await session.scalar(select(User).where(User.email == email_norm))
    if user is None or not verify_password(password, user.password_hash):
        record_failed_login(email_norm)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=_INVALID_CREDENTIALS)
    if user.status == "suspended":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=_INVALID_CREDENTIALS)
    membership = await _primary_membership(session, user.id)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=_INVALID_CREDENTIALS)
    reset_login_attempts(email_norm)
    return await _issue_session(session, user=user, workspace_id=membership.workspace_id, cfg=cfg)


async def _issue_session(
    session: AsyncSession,
    *,
    user: User,
    workspace_id: uuid.UUID,
    cfg: Settings,
) -> AuthSession:
    from multiagent_os.auth.tokens import access_token_for_user

    access = access_token_for_user(
        user_id=user.id,
        workspace_id=workspace_id,
        role=user.role,
        settings=cfg,
    )
    raw = new_opaque_token()
    family = new_family_id()
    refresh = RefreshToken(
        user_id=user.id,
        family_id=family,
        token_hash=hash_opaque_token(raw),
        expires_at=refresh_expires_at(cfg),
    )
    session.add(refresh)
    return AuthSession(user=user, workspace_id=workspace_id, access_token=access, refresh_raw=raw)


class RefreshReuseError(Exception):
    pass


async def rotate_refresh_token(
    session: AsyncSession,
    *,
    raw_refresh: str,
    settings: Settings | None = None,
) -> AuthSession:
    cfg = settings or get_settings()
    token_hash = hash_opaque_token(raw_refresh)
    row = await session.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    now = datetime.now(UTC)
    if row.revoked_at is not None:
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == row.family_id)
            .values(revoked_at=now)
        )
        raise RefreshReuseError("refresh token reuse detected")
    if row.expires_at <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    user = await session.get(User, row.user_id)
    if user is None or user.status == "suspended":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid session")
    membership = await _primary_membership(session, user.id)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    new_raw = new_opaque_token()
    new_row = RefreshToken(
        user_id=user.id,
        family_id=row.family_id,
        token_hash=hash_opaque_token(new_raw),
        expires_at=refresh_expires_at(cfg),
    )
    session.add(new_row)
    await session.flush()
    row.revoked_at = now
    row.replaced_by_token_id = new_row.id
    from multiagent_os.auth.tokens import access_token_for_user

    access = access_token_for_user(
        user_id=user.id,
        workspace_id=membership.workspace_id,
        role=user.role,
        settings=cfg,
    )
    return AuthSession(
        user=user,
        workspace_id=membership.workspace_id,
        access_token=access,
        refresh_raw=new_raw,
    )


async def revoke_refresh_token(session: AsyncSession, raw_refresh: str | None) -> None:
    if not raw_refresh:
        return
    token_hash = hash_opaque_token(raw_refresh)
    row = await session.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if row is None:
        return
    now = datetime.now(UTC)
    await session.execute(
        update(RefreshToken).where(RefreshToken.family_id == row.family_id).values(revoked_at=now)
    )


async def create_signup_invite(
    session: AsyncSession,
    *,
    created_by: User,
    ttl_days: int = 7,
) -> str:
    from datetime import timedelta

    raw = new_opaque_token()
    invite = Invite(
        invite_kind="signup",
        token_hash=hash_opaque_token(raw),
        created_by_user_id=created_by.id,
        expires_at=datetime.now(UTC) + timedelta(days=ttl_days),
    )
    session.add(invite)
    return raw
