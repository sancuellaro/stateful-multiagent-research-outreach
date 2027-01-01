"""Access JWTs and opaque refresh token helpers."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from multiagent_os.core.config import Settings, get_settings

_ALGORITHM = "HS256"


def hash_opaque_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def new_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def new_family_id() -> uuid.UUID:
    return uuid.uuid4()


def access_token_for_user(
    *,
    user_id: uuid.UUID,
    workspace_id: uuid.UUID,
    role: str,
    settings: Settings | None = None,
) -> str:
    cfg = settings or get_settings()
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=cfg.access_token_minutes)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "wid": str(workspace_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "iss": cfg.jwt_issuer,
        "aud": cfg.jwt_audience,
    }
    return jwt.encode(payload, cfg.jwt_secret, algorithm=_ALGORITHM)


def decode_access_token(token: str, settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    return jwt.decode(
        token,
        cfg.jwt_secret,
        algorithms=[_ALGORITHM],
        issuer=cfg.jwt_issuer,
        audience=cfg.jwt_audience,
    )


def refresh_expires_at(settings: Settings | None = None) -> datetime:
    cfg = settings or get_settings()
    return datetime.now(UTC) + timedelta(days=cfg.refresh_token_days)
