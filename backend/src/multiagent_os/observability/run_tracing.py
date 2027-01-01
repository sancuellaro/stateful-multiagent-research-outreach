"""Per-run Langfuse session (CallbackHandler + propagate_attributes)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from langchain_core.callbacks.base import BaseCallbackHandler

from multiagent_os.observability.client import ensure_langfuse_client, langfuse_enabled


@dataclass
class RunTraceSession:
    workspace_id: uuid.UUID
    user_id: uuid.UUID
    run_id: uuid.UUID
    graph_name: str
    handler: BaseCallbackHandler
    trace_id: str | None = field(default=None)

    @property
    def callbacks(self) -> list[BaseCallbackHandler]:
        return [self.handler]

    @contextmanager
    def propagate(self) -> Iterator[None]:
        from langfuse import propagate_attributes

        metadata = {
            "tenant_id": str(self.workspace_id),
            "graph_name": self.graph_name,
            "run_id": str(self.run_id),
        }
        with propagate_attributes(
            user_id=str(self.user_id),
            session_id=str(self.run_id),
            tags=[self.graph_name, "agent_run"],
            metadata=metadata,
        ):
            yield

    def capture_trace_id(self) -> str | None:
        trace_id = getattr(self.handler, "last_trace_id", None) or getattr(
            self.handler,
            "trace_id",
            None,
        )
        if trace_id is not None:
            self.trace_id = str(trace_id)
            return self.trace_id
        client = ensure_langfuse_client()
        if client is None:
            return None
        for attr in ("get_current_trace_id", "get_trace_id"):
            fn = getattr(client, attr, None)
            if callable(fn):
                try:
                    tid = fn()
                    if tid:
                        self.trace_id = str(tid)
                        return self.trace_id
                except (OSError, RuntimeError, TypeError, ValueError):
                    continue
        return self.trace_id


def begin_run_trace_session(
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    run_id: uuid.UUID,
    graph_name: str,
) -> RunTraceSession | None:
    if not langfuse_enabled():
        return None
    if ensure_langfuse_client() is None:
        return None
    try:
        from langfuse.langchain import CallbackHandler
    except ImportError:
        return None
    handler: Any = CallbackHandler()
    return RunTraceSession(
        workspace_id=workspace_id,
        user_id=user_id,
        run_id=run_id,
        graph_name=graph_name,
        handler=handler,
    )
