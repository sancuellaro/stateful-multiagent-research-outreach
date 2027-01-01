"""Langfuse client lifecycle (optional; no network when disabled)."""

from __future__ import annotations

import logging
from typing import Any

from multiagent_os.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

_client: Any | None = None
_initialized: bool = False


def langfuse_enabled(settings: Settings | None = None) -> bool:
    cfg = settings or get_settings()
    pub = (cfg.langfuse_public_key or "").strip()
    sec = (cfg.langfuse_secret_key or "").strip()
    return bool(pub and sec)


def ensure_langfuse_client(settings: Settings | None = None) -> Any | None:
    global _client, _initialized
    if not langfuse_enabled(settings):
        return None
    if _client is not None:
        return _client
    cfg = settings or get_settings()
    try:
        from langfuse import Langfuse

        from multiagent_os.observability.masking import build_langfuse_mask
    except ImportError:
        logger.warning("langfuse package not installed; tracing disabled")
        return None

    host = (cfg.langfuse_host or "").strip() or "https://cloud.langfuse.com"
    _client = Langfuse(
        public_key=cfg.langfuse_public_key,
        secret_key=cfg.langfuse_secret_key,
        host=host,
        mask=build_langfuse_mask(capture_content=cfg.langfuse_capture_content),
    )
    _initialized = True
    return _client


def flush_langfuse() -> None:
    if _client is None:
        return
    try:
        _client.flush()
    except (OSError, RuntimeError, ValueError) as exc:
        logger.debug("langfuse flush skipped: %s", exc)


def shutdown_langfuse() -> None:
    flush_langfuse()
    if _client is not None:
        try:
            _client.shutdown()
        except (OSError, RuntimeError, ValueError) as exc:
            logger.debug("langfuse shutdown skipped: %s", exc)
    reset_langfuse_client_for_tests()


def reset_langfuse_client_for_tests() -> None:
    global _client, _initialized
    _client = None
    _initialized = False


def was_langfuse_initialized() -> bool:
    return _initialized
