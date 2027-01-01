"""Mock interview interrupt loop and persistence."""

from __future__ import annotations

import uuid
from dataclasses import replace

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.mock_interview.graph import build_mock_interview_graph
from multiagent_os.agents.mock_interview.model import DefaultMockInterviewEvaluator
from multiagent_os.agents.mock_interview.persist import RecordingMockInterviewStore
from multiagent_os.agents.mock_interview.schemas import (
    DimensionScore,
    MockInterviewAnswer,
    TurnEvaluation,
)
from multiagent_os.agents.mock_interview.state import MockInterviewState
from multiagent_os.agents.policies import make_policy_state

pytestmark = pytest.mark.asyncio


def _ctx(*, store: RecordingMockInterviewStore) -> ResearchRunContext:
    base = ResearchRunContext(
        workspace_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        policy_state=make_policy_state(),
    )
    return replace(
        base,
        mock_interview_evaluator=DefaultMockInterviewEvaluator(),
        mock_interview_store=store,
    )


def _questions() -> list[dict[str, str]]:
    return [
        {
            "question_id": "q1",
            "prompt": "Describe a production incident you handled.",
            "category": "behavioral",
        },
        {
            "question_id": "q2",
            "prompt": "How do you design a rate limiter?",
            "category": "technical",
        },
    ]


async def test_mock_interview_two_turns_resumable() -> None:
    store = RecordingMockInterviewStore()
    run_id = uuid.uuid4()
    ctx = _ctx(store=store)
    graph = build_mock_interview_graph(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": str(run_id)}}
    initial: MockInterviewState = {
        "language": "en",
        "opportunity_title": "Platform Engineer",
        "questions": _questions(),
        "evidence_snippets": {"e1": "Operated billing APIs in Python."},
    }
    paused = await graph.ainvoke(initial, config, context=ctx)
    assert paused.get("__interrupt__")

    answer1 = MockInterviewAnswer(
        text=(
            "First I triaged metrics because latency spiked. "
            "Then I rolled back the feature flag and verified recovery."
        ),
    )
    mid = await graph.ainvoke(Command(resume=answer1.model_dump()), config, context=ctx)
    if mid.get("__interrupt__"):
        answer2 = MockInterviewAnswer(
            text=(
                "I would use a token bucket per tenant because it bounds burst traffic. "
                "Then I would store counters in Redis with TTL."
            ),
        )
        final = await graph.ainvoke(Command(resume=answer2.model_dump()), config, context=ctx)
    else:
        final = mid
    while final.get("__interrupt__"):
        extra = MockInterviewAnswer(text="I would add metrics and alerts for saturation.")
        final = await graph.ainvoke(Command(resume=extra.model_dump()), config, context=ctx)

    assert final.get("mock_interview_complete")
    report = final.get("final_report") or {}
    assert len(report.get("priorities") or []) == 3
    assert store.saved
    assert len(report.get("study_brief_offers") or []) == 3


async def test_follow_up_interrupt_when_score_low() -> None:
    quote = "Short answer."
    low = TurnEvaluation(
        question_id="q1",
        answer_quote=quote,
        dimensions=[
            DimensionScore(
                dimension="technical_depth",
                score=1,
                anchor_summary="a",
                answer_quote=quote,
            ),
            DimensionScore(
                dimension="clarity",
                score=1,
                anchor_summary="a",
                answer_quote=quote,
            ),
            DimensionScore(
                dimension="structure",
                score=2,
                anchor_summary="a",
                answer_quote=quote,
            ),
            DimensionScore(
                dimension="honesty",
                score=4,
                anchor_summary="a",
                answer_quote=quote,
            ),
        ],
        follow_up_prompt="Please elaborate with verified detail.",
    )

    class _Eval:
        def evaluate_turn(self, **kwargs: object) -> TurnEvaluation:
            _ = kwargs
            return low

    store = RecordingMockInterviewStore()
    run_id = uuid.uuid4()
    ctx = replace(
        _ctx(store=store),
        mock_interview_evaluator=_Eval(),
    )
    graph = build_mock_interview_graph(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": str(run_id)}}
    state: MockInterviewState = {
        "language": "es",
        "opportunity_title": "Role",
        "questions": [_questions()[0]],
        "evidence_snippets": {},
    }
    paused = await graph.ainvoke(state, config, context=ctx)
    assert paused.get("__interrupt__")
    first = await graph.ainvoke(
        Command(resume=MockInterviewAnswer(text=quote).model_dump()),
        config,
        context=ctx,
    )
    assert first.get("__interrupt__")
    resumed = await graph.ainvoke(
        Command(
            resume=MockInterviewAnswer(
                text="Primero revisé logs porque el servicio falló. Luego restauré el deployment.",
            ).model_dump(),
        ),
        config,
        context=ctx,
    )
    while resumed.get("__interrupt__"):
        resumed = await graph.ainvoke(
            Command(resume=MockInterviewAnswer(text="Luego validé las métricas.").model_dump()),
            config,
            context=ctx,
        )
    assert resumed.get("mock_interview_complete")
