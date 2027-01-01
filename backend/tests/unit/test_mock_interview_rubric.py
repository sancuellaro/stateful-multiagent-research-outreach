"""Rubric quoting rules."""

from __future__ import annotations

import pytest

from multiagent_os.agents.mock_interview.rubric import (
    honesty_penalty_flags,
    validate_turn_evaluation,
)
from multiagent_os.agents.mock_interview.schemas import (
    DimensionScore,
    TurnEvaluation,
)


def _eval(*, quote: str) -> TurnEvaluation:
    dims = [
        DimensionScore(
            dimension="technical_depth",
            score=3,
            anchor_summary="a",
            answer_quote=quote,
        ),
        DimensionScore(
            dimension="clarity",
            score=3,
            anchor_summary="a",
            answer_quote=quote,
        ),
        DimensionScore(
            dimension="structure",
            score=3,
            anchor_summary="a",
            answer_quote=quote,
        ),
        DimensionScore(
            dimension="honesty",
            score=3,
            anchor_summary="a",
            answer_quote=quote,
        ),
    ]
    return TurnEvaluation(question_id="q1", answer_quote=quote, dimensions=dims)


def test_no_quote_no_score() -> None:
    with pytest.raises(ValueError):
        validate_turn_evaluation(
            _eval(quote="missing from body"),
            answer="The candidate spoke about APIs only.",
        )


def test_honesty_flags_strong_claim_without_evidence() -> None:
    flags = honesty_penalty_flags(
        "I led a team and improved throughput by 40%.",
        {},
    )
    assert flags


def test_valid_quote_accepted() -> None:
    answer = "First I designed the cache layer because latency mattered."
    row = _eval(quote=answer)
    assert validate_turn_evaluation(row, answer=answer).question_id == "q1"
