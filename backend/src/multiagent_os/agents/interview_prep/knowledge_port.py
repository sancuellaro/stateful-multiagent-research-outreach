"""Knowledge chunk lookup for study links (injectable)."""

from __future__ import annotations

import uuid
from typing import Protocol

from multiagent_os.agents.interview_prep.schemas import StudyChunkLink


class KnowledgeChunkPort(Protocol):
    async def search_chunks(self, query: str, *, limit: int = 3) -> list[StudyChunkLink]: ...


class RecordingKnowledgeChunkPort:
    def __init__(self, *, by_query: dict[str, list[StudyChunkLink]] | None = None) -> None:
        self._by_query = by_query or {}
        self.calls: list[tuple[str, int]] = []

    async def search_chunks(self, query: str, *, limit: int = 3) -> list[StudyChunkLink]:
        self.calls.append((query, limit))
        return list(self._by_query.get(query, []))[:limit]


class EmptyKnowledgeChunkPort:
    async def search_chunks(self, query: str, *, limit: int = 3) -> list[StudyChunkLink]:
        _ = query, limit
        return []


def chunk_link(chunk_id: uuid.UUID, *, label: str) -> StudyChunkLink:
    return StudyChunkLink(chunk_id=chunk_id, label=label)
