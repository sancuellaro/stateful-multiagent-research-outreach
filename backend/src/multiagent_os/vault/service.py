"""Vault CRUD — ciphertext at rest only; plaintext never logged."""

from __future__ import annotations

import base64
import uuid
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.core.config import Settings, get_settings
from multiagent_os.db.models import ApiKeyEncrypted
from multiagent_os.vault.crypto import (
    CURRENT_KEY_VERSION,
    EncryptedBlob,
    decode_master_key,
    decrypt_secret,
    encrypt_secret,
)

ProviderName = Literal["openai", "anthropic", "google", "openrouter", "mock"]

ALLOWED_PROVIDERS: frozenset[str] = frozenset(
    {"openai", "anthropic", "google", "openrouter", "mock"},
)


def last_four(secret: str) -> str:
    trimmed = secret.strip()
    if len(trimmed) < 4:
        return "****"
    return trimmed[-4:]


def _encode_blob(blob: EncryptedBlob) -> tuple[str, str]:
    nonce_b64 = base64.b64encode(blob.nonce).decode("ascii")
    ct_b64 = base64.b64encode(blob.ciphertext).decode("ascii")
    return nonce_b64, ct_b64


def _decode_blob(*, nonce_b64: str, ct_b64: str, key_version: int) -> EncryptedBlob:
    return EncryptedBlob(
        nonce=base64.b64decode(nonce_b64.encode("ascii")),
        ciphertext=base64.b64decode(ct_b64.encode("ascii")),
        key_version=key_version,
    )


async def upsert_workspace_secret(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    provider: str,
    api_key: str,
    settings: Settings | None = None,
) -> ApiKeyEncrypted:
    if provider not in ALLOWED_PROVIDERS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown provider")
    cfg = settings or get_settings()
    master = decode_master_key(cfg.master_encryption_key)
    blob = encrypt_secret(
        plaintext=api_key,
        workspace_id=workspace_id,
        provider=provider,
        master_key=master,
    )
    nonce_b64, ct_b64 = _encode_blob(blob)
    existing = await session.scalar(
        select(ApiKeyEncrypted).where(
            ApiKeyEncrypted.workspace_id == workspace_id,
            ApiKeyEncrypted.provider == provider,
        )
    )
    if existing is not None:
        existing.ciphertext = ct_b64
        existing.nonce = nonce_b64
        existing.key_version = CURRENT_KEY_VERSION
        existing.last4 = last_four(api_key)
        return existing
    row = ApiKeyEncrypted(
        workspace_id=workspace_id,
        provider=provider,
        last4=last_four(api_key),
        ciphertext=ct_b64,
        nonce=nonce_b64,
        key_version=CURRENT_KEY_VERSION,
    )
    session.add(row)
    await session.flush()
    return row


async def list_workspace_secrets(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> list[ApiKeyEncrypted]:
    rows = await session.scalars(
        select(ApiKeyEncrypted)
        .where(ApiKeyEncrypted.workspace_id == workspace_id)
        .order_by(ApiKeyEncrypted.provider)
    )
    return list(rows)


async def delete_workspace_secret(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    provider: str,
) -> bool:
    result = await session.execute(
        delete(ApiKeyEncrypted).where(
            ApiKeyEncrypted.workspace_id == workspace_id,
            ApiKeyEncrypted.provider == provider,
        )
    )
    return bool(getattr(result, "rowcount", 0) > 0)


async def decrypt_workspace_secret(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    provider: str,
    settings: Settings | None = None,
) -> str | None:
    row = await session.scalar(
        select(ApiKeyEncrypted).where(
            ApiKeyEncrypted.workspace_id == workspace_id,
            ApiKeyEncrypted.provider == provider,
        )
    )
    if row is None:
        return None
    cfg = settings or get_settings()
    master = decode_master_key(cfg.master_encryption_key)
    blob = _decode_blob(nonce_b64=row.nonce, ct_b64=row.ciphertext, key_version=row.key_version)
    return decrypt_secret(
        blob=blob,
        workspace_id=workspace_id,
        provider=provider,
        master_key=master,
    )


async def verify_workspace_secret(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    provider: str,
    settings: Settings | None = None,
) -> None:
    try:
        secret = await decrypt_workspace_secret(
            session,
            workspace_id=workspace_id,
            provider=provider,
            settings=settings,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Stored key could not be decrypted",
        ) from exc
    if secret is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No key for provider")
    if provider == "mock":
        return
    # Non-mock: format-only check without logging or echoing the secret.
    if len(secret.strip()) < 8:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid key format")
