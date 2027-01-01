"""Sanitized custom progress payloads for LangGraph stream writers."""

from __future__ import annotations

from typing import Any

_ALLOWED_PROGRESS_KEYS = frozenset({"phase", "status", "node", "detail"})


def sanitize_progress_payload(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {"detail": "progress"}
    out: dict[str, str] = {}
    for key, value in raw.items():
        if key not in _ALLOWED_PROGRESS_KEYS:
            continue
        if isinstance(value, str) and value.strip():
            out[key] = value.strip()[:256]
    if not out:
        out["detail"] = "progress"
    return out


def emit_run_progress(*, phase: str, status: str, node: str | None = None) -> None:
    """Emit a UI-safe progress event (no prompts, secrets, or untrusted text)."""
    from langgraph.config import get_stream_writer

    payload: dict[str, str] = {"phase": phase[:64], "status": status[:64]}
    if node:
        payload["node"] = node[:128]
    get_stream_writer()(payload)
