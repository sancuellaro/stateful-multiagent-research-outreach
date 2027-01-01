"""Stale opportunity score flag."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from multiagent_os.db.models import JobOpportunityScore
from multiagent_os.opportunities.scoring import mark_scores_stale_for_workspace


@pytest.mark.asyncio
async def test_opportunity_stale_flag_marked() -> None:
    from unittest.mock import AsyncMock, MagicMock

    row = JobOpportunityScore(
        workspace_id=uuid.uuid4(),
        job_id=uuid.uuid4(),
        prefilter_score=50.0,
        prefilter_reasons=[],
        scorer_version="opportunity-rank/v1",
        scored_at=datetime.now(UTC),
        stale=False,
    )
    session = AsyncMock()
    session.scalars = AsyncMock(return_value=MagicMock(all=MagicMock(return_value=[row])))
    count = await mark_scores_stale_for_workspace(session, workspace_id=row.workspace_id)
    assert count == 1
    assert row.stale is True
