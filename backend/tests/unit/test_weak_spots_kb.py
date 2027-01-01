"""Weak spot knowledge docs are not evidence."""

from __future__ import annotations

import uuid

import pytest

from multiagent_os.knowledge.source_types import WEAK_SPOT_SOURCE_TYPE, is_grounding_eligible
from multiagent_os.knowledge.weak_spots import save_weak_spot_documents

pytestmark = pytest.mark.asyncio


class _Session:
    def __init__(self) -> None:
        self.rows: list[object] = []

    def add(self, row: object) -> None:
        self.rows.append(row)

    async def flush(self) -> None:
        return None


async def test_weak_spot_source_excluded_from_grounding() -> None:
    assert not is_grounding_eligible(WEAK_SPOT_SOURCE_TYPE)


async def test_save_weak_spot_documents_kind_field() -> None:
    session = _Session()
    ws = uuid.uuid4()
    rows = await save_weak_spot_documents(
        session,  # type: ignore[arg-type]
        workspace_id=ws,
        opportunity_title="Role",
        weak_spots=["system design pacing"],
    )
    assert len(rows) == 1
    assert rows[0].source_type == WEAK_SPOT_SOURCE_TYPE
    assert '"kind": "weak_spot"' in rows[0].body_text
