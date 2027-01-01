"""Vault cryptography unit tests."""

from __future__ import annotations

import uuid

import pytest
from cryptography.exceptions import InvalidTag

from multiagent_os.vault.crypto import (
    CURRENT_KEY_VERSION,
    EncryptedBlob,
    decrypt_secret,
    encrypt_secret,
)


def test_encrypt_decrypt_roundtrip() -> None:
    master = bytes.fromhex("ab" * 32)
    workspace_id = uuid.uuid4()
    blob = encrypt_secret(
        plaintext="sk-test-VALUE-9876",
        workspace_id=workspace_id,
        provider="openai",
        master_key=master,
    )
    out = decrypt_secret(
        blob=blob,
        workspace_id=workspace_id,
        provider="openai",
        master_key=master,
    )
    assert out == "sk-test-VALUE-9876"


def test_aad_mismatch_fails() -> None:
    master = bytes.fromhex("cd" * 32)
    workspace_id = uuid.uuid4()
    blob = encrypt_secret(
        plaintext="secret-value",
        workspace_id=workspace_id,
        provider="openai",
        master_key=master,
    )
    with pytest.raises(InvalidTag):
        decrypt_secret(
            blob=blob,
            workspace_id=workspace_id,
            provider="anthropic",
            master_key=master,
        )


def test_key_version_guard() -> None:
    master = bytes.fromhex("ef" * 32)
    workspace_id = uuid.uuid4()
    blob = EncryptedBlob(nonce=b"\x00" * 12, ciphertext=b"short", key_version=99)
    with pytest.raises(ValueError, match="Unsupported"):
        decrypt_secret(
            blob=blob,
            workspace_id=workspace_id,
            provider="mock",
            master_key=master,
        )


def test_nonce_unique_per_encryption() -> None:
    master = bytes.fromhex("11" * 32)
    workspace_id = uuid.uuid4()
    first = encrypt_secret(
        plaintext="same",
        workspace_id=workspace_id,
        provider="mock",
        master_key=master,
    )
    second = encrypt_secret(
        plaintext="same",
        workspace_id=workspace_id,
        provider="mock",
        master_key=master,
    )
    assert first.nonce != second.nonce
    assert first.ciphertext != second.ciphertext
    assert first.key_version == CURRENT_KEY_VERSION
