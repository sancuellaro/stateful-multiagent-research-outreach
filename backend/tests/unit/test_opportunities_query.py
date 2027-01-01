"""Opportunity list helpers."""

from __future__ import annotations

from multiagent_os.db.models import JobOpportunityScore
from multiagent_os.opportunities.query import _effective_score, _filtered_out_reasons


def test_effective_score_prefers_role_fit() -> None:
    row = JobOpportunityScore(
        workspace_id=None,  # type: ignore[arg-type]
        job_id=None,  # type: ignore[arg-type]
        prefilter_score=40,
        role_fit_score=82.5,
        scorer_version="test",
        scored_at=None,  # type: ignore[arg-type]
    )
    assert _effective_score(row) == 82.5


def test_filtered_out_reasons_only_failed() -> None:
    row = JobOpportunityScore(
        workspace_id=None,  # type: ignore[arg-type]
        job_id=None,  # type: ignore[arg-type]
        prefilter_score=10,
        prefilter_reasons=[
            {"code": "ok", "message": "fine", "passed": True},
            {"code": "bad", "message": "nope", "passed": False},
        ],
        scorer_version="test",
        scored_at=None,  # type: ignore[arg-type]
    )
    out = _filtered_out_reasons(row)
    assert len(out) == 1
    assert out[0]["code"] == "bad"
