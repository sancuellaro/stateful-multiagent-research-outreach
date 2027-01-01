"""LLM invocation context (tenant-safe)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.llm.catalog import TaskKind


@dataclass(frozen=True)
class LlmCallContext:
    workspace_id: uuid.UUID
    session: AsyncSession
    user_id: uuid.UUID | None = None
    run_id: uuid.UUID | None = None
    node: str | None = None
    task: TaskKind | None = None
