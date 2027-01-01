"""Persistence ports for mock interview outcomes."""

from __future__ import annotations

import uuid
from typing import Protocol

from multiagent_os.agents.mock_interview.schemas import StudyBriefOffer


class MockInterviewStorePort(Protocol):
    async def save_weak_spots(
        self,
        *,
        workspace_id: uuid.UUID,
        opportunity_title: str,
        weak_spots: list[str],
        session_id: uuid.UUID | None = None,
    ) -> list[str]: ...

    def study_brief_offers(
        self,
        *,
        opportunity_title: str,
        priorities: list[str],
    ) -> list[StudyBriefOffer]: ...


class RecordingMockInterviewStore:
    def __init__(self) -> None:
        self.saved: list[tuple[str, list[str]]] = []

    async def save_weak_spots(
        self,
        *,
        workspace_id: uuid.UUID,
        opportunity_title: str,
        weak_spots: list[str],
        session_id: uuid.UUID | None = None,
    ) -> list[str]:
        _ = workspace_id, session_id
        self.saved.append((opportunity_title, list(weak_spots)))
        return [str(uuid.uuid4()) for _ in weak_spots]

    def study_brief_offers(
        self,
        *,
        opportunity_title: str,
        priorities: list[str],
    ) -> list[StudyBriefOffer]:
        return [
            StudyBriefOffer(topic=topic, opportunity_title=opportunity_title)
            for topic in priorities
        ]


class NoOpMockInterviewStore:
    async def save_weak_spots(
        self,
        *,
        workspace_id: uuid.UUID,
        opportunity_title: str,
        weak_spots: list[str],
        session_id: uuid.UUID | None = None,
    ) -> list[str]:
        _ = workspace_id, opportunity_title, weak_spots, session_id
        return []

    def study_brief_offers(
        self,
        *,
        opportunity_title: str,
        priorities: list[str],
    ) -> list[StudyBriefOffer]:
        return [
            StudyBriefOffer(topic=topic, opportunity_title=opportunity_title)
            for topic in priorities
        ]
