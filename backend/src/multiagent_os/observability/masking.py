"""Redact sensitive text before Langfuse export."""

from __future__ import annotations

import re
from typing import Any

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?\d{1,3}[-.\s]?)?(?:\(\d{2,4}\)[-.\s]?)?\d{3}[-.\s]?\d{4}(?!\d)",
)
API_KEY_RE = re.compile(
    r"(sk-[A-Za-z0-9]{8,}|"
    r"Bearer\s+[A-Za-z0-9._-]{8,}|"
    r"api[_-]?key['\"]?\s*[:=]\s*['\"]?[A-Za-z0-9._-]{8,})",
    re.IGNORECASE,
)

_CONTENT_FIELD_NAMES = frozenset(
    {
        "body",
        "draft_body",
        "original_body",
        "job_description",
        "jd_text",
        "cv_text",
        "resume_text",
        "page_text",
        "wrapped_content",
        "new_content",
        "content",
    },
)


def _redact_string(text: str) -> str:
    out = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    out = PHONE_RE.sub("[REDACTED_PHONE]", out)
    out = API_KEY_RE.sub("[REDACTED_SECRET]", out)
    return out


def build_langfuse_mask(*, capture_content: bool) -> Any:
    """Return a Langfuse-compatible mask callable."""

    def _mask(data: Any, field: str | None = None) -> Any:
        try:
            if not capture_content and field in {"input", "output"}:
                return "<content redacted: LANGFUSE_CAPTURE_CONTENT=false>"
            if isinstance(data, str):
                return _redact_string(data)
            if isinstance(data, dict):
                redacted: dict[str, Any] = {}
                for key, value in data.items():
                    if not capture_content and (
                        key in _CONTENT_FIELD_NAMES
                        or key.endswith("_body")
                        or key.endswith("_text")
                    ):
                        redacted[key] = "<redacted>"
                    elif isinstance(value, str):
                        redacted[key] = _redact_string(value)
                    else:
                        redacted[key] = value
                return redacted
            if isinstance(data, list):
                return [_mask(item, field) for item in data]
            return data
        except (TypeError, ValueError, AttributeError):
            return "<fully masked due to failed mask function>"

    return _mask


def mask_value_for_tests(data: Any, *, capture_content: bool = False) -> Any:
    """Expose masking for unit tests without initializing Langfuse."""
    return build_langfuse_mask(capture_content=capture_content)(data, None)
