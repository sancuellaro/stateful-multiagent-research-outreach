#!/usr/bin/env python
"""Idempotent admin user seed from SEED_ADMIN_* environment variables."""

from __future__ import annotations

import asyncio
import os
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_REPO_ROOT / ".env", override=True)

if os.environ.get("POSTGRES_HOST") == "db":
    os.environ["POSTGRES_HOST"] = "127.0.0.1"
    user = os.environ["POSTGRES_APP_USER"]
    pwd = os.environ["DB_APP_PASSWORD"]
    host = os.environ["POSTGRES_HOST"]
    port = os.environ["POSTGRES_PORT"]
    db = os.environ["POSTGRES_DB"]
    os.environ["DATABASE_URL"] = f"postgresql+psycopg://{user}:{pwd}@{host}:{port}/{db}"

from multiagent_os.auth.passwords import hash_password, is_strong_password
from multiagent_os.core.config import Settings, _is_placeholder, get_settings
from multiagent_os.db.models import Membership, User, Workspace
from multiagent_os.db.rls import TENANT_CONTEXT_SETTING
from multiagent_os.db.session import get_sessionmaker, reset_engine_cache
from sqlalchemy import select, text


def _validate_seed_password(settings: Settings) -> None:
    if _is_placeholder(settings.seed_admin_password):
        msg = "SEED_ADMIN_PASSWORD is missing or still a placeholder."
        raise SystemExit(msg)
    if not is_strong_password(settings.seed_admin_password):
        msg = "SEED_ADMIN_PASSWORD does not meet strength requirements (12+ chars, letters and digits)."
        raise SystemExit(msg)


def _slug_for(email: str) -> str:
    raw = "".join(ch if ch.isalnum() else "-" for ch in email.lower()).strip("-")
    return (raw or "admin")[:64]


async def _ensure_membership(session, user: User, email: str) -> None:
    membership = await session.scalar(select(Membership).where(Membership.user_id == user.id))
    if membership is not None:
        return
    workspace_id = uuid.uuid4()
    await session.execute(
        text("SELECT set_config(:key, :value, true)"),
        {"key": TENANT_CONTEXT_SETTING, "value": str(workspace_id)},
    )
    session.add(
        Workspace(
            id=workspace_id,
            name=f"{email} workspace",
            slug=_slug_for(email),
        )
    )
    await session.flush()
    session.add(Membership(user_id=user.id, workspace_id=workspace_id, member_role="owner"))


async def _run() -> None:
    get_settings.cache_clear()
    reset_engine_cache()
    settings = get_settings()
    _validate_seed_password(settings)
    email = settings.seed_admin_email.strip().lower()
    factory = get_sessionmaker()
    async with factory() as session:
        async with session.begin():
            existing = await session.scalar(select(User).where(User.email == email))
            if existing is not None:
                if existing.role != "admin":
                    existing.role = "admin"
                existing.status = "active"
                await _ensure_membership(session, existing, email)
                print(f"Admin user already exists for {email}")
                return
            user = User(
                email=email,
                password_hash=hash_password(settings.seed_admin_password),
                role="admin",
                status="active",
            )
            session.add(user)
            await session.flush()
            await _ensure_membership(session, user, email)
            print(f"Created admin user {email}")


def main() -> None:
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_run())


if __name__ == "__main__":
    main()
