"""Langfuse observability (disabled mode, masking, metadata)."""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from multiagent_os.core.config import get_settings
from multiagent_os.observability.client import (
    ensure_langfuse_client,
    langfuse_enabled,
    reset_langfuse_client_for_tests,
    was_langfuse_initialized,
)
from multiagent_os.observability.masking import mask_value_for_tests
from multiagent_os.observability.run_tracing import begin_run_trace_session
from multiagent_os.observability.trajectory import record_tool_trajectory


@pytest.fixture(autouse=True)
def _reset_langfuse() -> None:
    reset_langfuse_client_for_tests()
    get_settings.cache_clear()
    yield
    reset_langfuse_client_for_tests()
    get_settings.cache_clear()


def test_langfuse_disabled_when_keys_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    get_settings.cache_clear()
    assert langfuse_enabled() is False
    assert ensure_langfuse_client() is None
    assert was_langfuse_initialized() is False


def test_masking_redacts_email_and_content() -> None:
    raw = "Contact admin@example.com or call 555-123-4567 with sk-abcd1234567890"
    masked = mask_value_for_tests(raw, capture_content=False)
    assert "admin@example.com" not in str(masked)
    assert "REDACTED" in str(masked)
    body = mask_value_for_tests({"body": "long cv text", "title": "ok"}, capture_content=False)
    assert isinstance(body, dict)
    assert body["body"] == "<redacted>"
    assert body["title"] == "ok"


def test_run_trace_session_propagate_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("langfuse")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test-langfuse-public-key")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test-langfuse-secret-key-16")
    get_settings.cache_clear()

    captured: dict[str, Any] = {}

    @contextmanager
    def fake_propagate(**kwargs: Any):  # type: ignore[no-untyped-def]
        captured.update(kwargs)
        yield

    mock_handler = MagicMock()
    mock_handler.last_trace_id = "trace-abc"

    with (
        patch("langfuse.langchain.CallbackHandler", return_value=mock_handler),
        patch(
            "multiagent_os.observability.run_tracing.ensure_langfuse_client",
            return_value=MagicMock(),
        ),
        patch("langfuse.propagate_attributes", fake_propagate),
    ):
        wid = uuid.uuid4()
        uid = uuid.uuid4()
        rid = uuid.uuid4()
        session = begin_run_trace_session(
            workspace_id=wid,
            user_id=uid,
            run_id=rid,
            graph_name="research_pipeline",
        )
        assert session is not None
        with session.propagate():
            pass
        assert session.capture_trace_id() == "trace-abc"
    assert captured["user_id"] == str(uid)
    assert captured["session_id"] == str(rid)
    assert captured["metadata"]["tenant_id"] == str(wid)


def test_tool_trajectory_no_client(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    get_settings.cache_clear()
    record_tool_trajectory(
        agent="intake_research",
        node="research_loop",
        tool="fetch_public_page",
        arguments={"url": "https://example.com"},
        status="ok",
    )
