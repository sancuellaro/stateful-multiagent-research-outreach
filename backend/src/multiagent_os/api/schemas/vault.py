"""Vault API schemas — no plaintext secrets in responses."""

from __future__ import annotations

from pydantic import BaseModel, Field


class VaultSecretCreate(BaseModel):
    provider: str = Field(min_length=2, max_length=32)
    api_key: str = Field(min_length=8, max_length=512)


class VaultSecretItem(BaseModel):
    provider: str
    last4: str


class VaultSecretList(BaseModel):
    secrets: list[VaultSecretItem]


class VaultTestResponse(BaseModel):
    ok: bool
    provider: str
