"""Configuration validation tests."""

from __future__ import annotations

import pytest

from multiagent_os.core.config import Settings, get_settings


def test_get_settings_accepts_valid_env() -> None:
    settings = get_settings()
    assert settings.llm_provider == "mock"
    assert settings.signup_mode == "invite"


def test_rejects_placeholder_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("JWT_SECRET", "__GENERATE__")
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings()
