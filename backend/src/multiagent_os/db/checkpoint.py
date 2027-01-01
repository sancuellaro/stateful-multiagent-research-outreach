"""LangGraph checkpointer selection (set by worker; memory fallback in tests)."""

from __future__ import annotations

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver

_checkpointer: BaseCheckpointSaver[str] | None = None


def sqlalchemy_to_psycopg_dsn(url: str) -> str:
    if url.startswith("postgresql+asyncpg://"):
        return "postgresql://" + url.removeprefix("postgresql+asyncpg://")
    if url.startswith("postgresql+psycopg://"):
        return "postgresql://" + url.removeprefix("postgresql+psycopg://")
    return url


def set_checkpointer(saver: BaseCheckpointSaver[str]) -> None:
    global _checkpointer
    _checkpointer = saver


def get_checkpointer() -> BaseCheckpointSaver[str]:
    if _checkpointer is None:
        return MemorySaver()
    return _checkpointer


def reset_checkpointer_for_tests() -> None:
    global _checkpointer
    _checkpointer = None
