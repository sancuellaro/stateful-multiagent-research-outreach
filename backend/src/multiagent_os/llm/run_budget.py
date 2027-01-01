"""Bind the current run budget so the metered chat wrapper can record usage."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from multiagent_os.agents.policies import RunBudgetTracker


@dataclass(frozen=True)
class BoundRunBudget:
    workspace_id: uuid.UUID
    run_id: uuid.UUID
    tracker: RunBudgetTracker


_CURRENT: ContextVar[BoundRunBudget | None] = ContextVar("run_budget", default=None)


def current_run_budget() -> BoundRunBudget | None:
    return _CURRENT.get()


@contextmanager
def bind_run_budget(
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    tracker: RunBudgetTracker,
) -> Iterator[BoundRunBudget]:
    bound = BoundRunBudget(workspace_id=workspace_id, run_id=run_id, tracker=tracker)
    token = _CURRENT.set(bound)
    try:
        yield bound
    finally:
        _CURRENT.reset(token)
