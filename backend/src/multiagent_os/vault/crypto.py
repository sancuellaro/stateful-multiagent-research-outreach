"""AES-256-GCM vault encryption (cryptography library only)."""

from __future__ import annotations

import binascii
import os
import uuid
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

CURRENT_KEY_VERSION = 1
_NONCE_BYTES = 12


@dataclass(frozen=True)
class EncryptedBlob:
    nonce: bytes
    ciphertext: bytes
    key_version: int


def decode_master_key(raw: str) -> bytes:
    stripped = raw.strip()
    try:
        key = bytes.fromhex(stripped)
    except binascii.Error as exc:
        msg = "MASTER_ENCRYPTION_KEY must be 64 hex characters (32 bytes)"
        raise ValueError(msg) from exc
    if len(key) != 32:
        msg = "MASTER_ENCRYPTION_KEY must decode to 32 bytes"
        raise ValueError(msg)
    return key


def _aad(workspace_id: uuid.UUID, provider: str) -> bytes:
    return f"{workspace_id}:{provider}".encode()


def encrypt_secret(
    *,
    plaintext: str,
    workspace_id: uuid.UUID,
    provider: str,
    master_key: bytes,
    key_version: int = CURRENT_KEY_VERSION,
) -> EncryptedBlob:
    nonce = os.urandom(_NONCE_BYTES)
    aesgcm = AESGCM(master_key)
    ciphertext = aesgcm.encrypt(_aad(workspace_id, provider), plaintext.encode("utf-8"), nonce)
    return EncryptedBlob(nonce=nonce, ciphertext=ciphertext, key_version=key_version)


def decrypt_secret(
    *,
    blob: EncryptedBlob,
    workspace_id: uuid.UUID,
    provider: str,
    master_key: bytes,
) -> str:
    if blob.key_version != CURRENT_KEY_VERSION:
        msg = "Unsupported vault key version"
        raise ValueError(msg)
    aesgcm = AESGCM(master_key)
    plain = aesgcm.decrypt(_aad(workspace_id, provider), blob.ciphertext, blob.nonce)
    return plain.decode("utf-8")
