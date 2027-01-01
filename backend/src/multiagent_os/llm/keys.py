"""API key resolution for LLM calls."""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.core.config import Settings, get_settings
from multiagent_os.db.models import Workspace
from multiagent_os.llm.catalog import ProviderName
from multiagent_os.vault.service import decrypt_workspace_secret

KeySource = Literal["byok", "platform", "mock"]

_PLATFORM_ENV: dict[str, str] = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "google": "GOOGLE_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


@dataclass(frozen=True)
class ResolvedKey:
    api_key: str | None
    key_source: KeySource
    provider: ProviderName


async def resolve_provider_key(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    provider: ProviderName,
    settings: Settings | None = None,
) -> ResolvedKey:
    if provider == "mock":
        return ResolvedKey(api_key=None, key_source="mock", provider=provider)

    cfg = settings or get_settings()
    byok = await decrypt_workspace_secret(
        session, workspace_id=workspace_id, provider=provider, settings=cfg
    )
    if byok is not None:
        return ResolvedKey(api_key=byok, key_source="byok", provider=provider)

    workspace = await session.get(Workspace, workspace_id)
    if workspace is None or not workspace.managed_credits_enabled:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="No workspace API key and managed credits are not enabled",
        )

    env_var = _PLATFORM_ENV.get(provider)
    platform_key = os.environ.get(env_var or "", "").strip() if env_var else ""
    if not platform_key:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Platform key unavailable for provider",
        )
    return ResolvedKey(api_key=platform_key, key_source="platform", provider=provider)
