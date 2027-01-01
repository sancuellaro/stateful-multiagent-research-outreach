"""Graph-execution evals for the offline mock provider."""

from __future__ import annotations

import pytest

from multiagent_os.evals.graph_eval import run_graph_execution_evals

pytestmark = [pytest.mark.eval, pytest.mark.asyncio]


async def test_graph_execution_evals_pass_with_mock_provider() -> None:
    failures = await run_graph_execution_evals()
    assert failures == []
