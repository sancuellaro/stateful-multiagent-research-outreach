"""Structured logging (structlog) with redaction."""

from __future__ import annotations

import logging
import re
from typing import Any

import structlog

from multiagent_os.core.request_context import context_for_logging

_REDACT_KEYS = re.compile(
    r"(password|passwd|authorization|cookie|api[_-]?key|token|secret|bearer)",
    re.IGNORECASE,
)
_SK_LIKE = re.compile(r"\bsk-[A-Za-z0-9]{8,}\b")
_PROVIDER_KEY = re.compile(
    r"\b(?:x-api-key|apikey)\s*[:=]\s*[^\s,]+",
    re.IGNORECASE,
)
_SENSITIVE_CONTENT_KEYS = frozenset(
    {
        "prompt",
        "prompts",
        "cv_text",
        "cv",
        "resume",
        "job_description",
        "job_desc",
        "message_body",
        "system_prompt",
    }
)

_CONFIGURED = False


def _redact_value(key: str, value: Any, *, level_name: str) -> Any:
    if isinstance(value, dict):
        return {k: _redact_value(str(k), v, level_name=level_name) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_value(key, item, level_name=level_name) for item in value]
    if isinstance(value, str):
        lowered_key = key.lower()
        if level_name in {"info", "warning"} and lowered_key in _SENSITIVE_CONTENT_KEYS:
            return "[REDACTED]"
        if _REDACT_KEYS.search(key):
            return "[REDACTED]"
        redacted = _SK_LIKE.sub("[REDACTED]", value)
        redacted = _PROVIDER_KEY.sub("[REDACTED]", redacted)
        return redacted
    return value


def redact_sensitive_data(
    _logger: Any,
    method_name: str,
    event_dict: dict[str, Any],
) -> dict[str, Any]:
    level_name = str(event_dict.get("level", method_name)).lower()
    for key, value in list(event_dict.items()):
        if key in {"event", "timestamp", "level", "logger"}:
            continue
        event_dict[key] = _redact_value(str(key), value, level_name=level_name)
    return event_dict


def merge_request_context(
    _logger: Any,
    _method_name: str,
    event_dict: dict[str, Any],
) -> dict[str, Any]:
    for key, value in context_for_logging().items():
        event_dict.setdefault(key, value)
    return event_dict


def configure_logging(*, json_logs: bool) -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return
    _CONFIGURED = True

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        merge_request_context,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        redact_sensitive_data,
    ]
    if json_logs:
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None) -> Any:
    return structlog.get_logger(name)
