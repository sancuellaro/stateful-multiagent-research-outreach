"""Mock interview turn loop with interrupt() per answer."""

from __future__ import annotations

import uuid
from typing import Literal

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.mock_interview.model import (
    DefaultMockInterviewEvaluator,
    MockInterviewEvaluator,
)
from multiagent_os.agents.mock_interview.persist import (
    MockInterviewStorePort,
    NoOpMockInterviewStore,
)
from multiagent_os.agents.mock_interview.report import (
    build_final_report,
    weak_spots_from_evaluations,
)
from multiagent_os.agents.mock_interview.rubric import validate_turn_evaluation
from multiagent_os.agents.mock_interview.schemas import (
    AskInterruptPayload,
    MockInterviewAnswer,
    MockInterviewFailure,
    QuestionItem,
    TurnEvaluation,
)
from multiagent_os.agents.mock_interview.state import MockInterviewState

RouteAfterInit = Literal["ask_question", "finalize"]
RouteAfterEval = Literal["ask_follow_up", "advance_turn"]
RouteAfterAdvance = Literal["ask_question", "finalize"]


def _fail(payload: MockInterviewFailure) -> MockInterviewState:
    return {"failure": payload.model_dump(mode="json"), "mock_interview_complete": True}


def _evaluator(runtime: Runtime[ResearchRunContext]) -> MockInterviewEvaluator:
    custom = getattr(runtime.context, "mock_interview_evaluator", None)
    return custom if custom is not None else DefaultMockInterviewEvaluator()


def _store(runtime: Runtime[ResearchRunContext]) -> MockInterviewStorePort:
    custom = getattr(runtime.context, "mock_interview_store", None)
    return custom if custom is not None else NoOpMockInterviewStore()


def _questions(state: MockInterviewState) -> list[QuestionItem]:
    return [QuestionItem.model_validate(row) for row in state.get("questions") or []]


def _language(state: MockInterviewState) -> Literal["en", "es"]:
    lang = (state.get("language") or "en").lower()
    return "es" if lang.startswith("es") else "en"


def route_after_init(state: MockInterviewState) -> RouteAfterInit:
    if state.get("failure"):
        return "finalize"
    return "ask_question"


async def init_session(
    state: MockInterviewState,
    runtime: Runtime[ResearchRunContext],
) -> MockInterviewState:
    _ = runtime
    if not _questions(state):
        return _fail(MockInterviewFailure(code="input_invalid", message="questions required"))
    return {
        "question_index": 0,
        "follow_up_used": False,
        "follow_up_prompt": None,
    }


async def ask_question(
    state: MockInterviewState,
    runtime: Runtime[ResearchRunContext],
) -> MockInterviewState:
    _ = runtime
    questions = _questions(state)
    idx = int(state.get("question_index") or 0)
    if idx >= len(questions):
        return {}
    question = questions[idx]
    payload = AskInterruptPayload(
        turn_index=idx,
        question_id=question.question_id,
        prompt=question.prompt,
        language=_language(state),
        is_follow_up=False,
    )
    raw = interrupt(payload.model_dump(mode="json"), response_schema=MockInterviewAnswer)
    answer = (
        raw if isinstance(raw, MockInterviewAnswer) else MockInterviewAnswer.model_validate(raw)
    )
    return {"pending_answer": answer.text.strip()}


async def ask_follow_up(
    state: MockInterviewState,
    runtime: Runtime[ResearchRunContext],
) -> MockInterviewState:
    _ = runtime
    prompt = state.get("follow_up_prompt")
    if not prompt:
        return {}
    questions = _questions(state)
    idx = int(state.get("question_index") or 0)
    question = questions[idx]
    payload = AskInterruptPayload(
        turn_index=idx,
        question_id=question.question_id,
        prompt=prompt,
        language=_language(state),
        is_follow_up=True,
    )
    raw = interrupt(payload.model_dump(mode="json"), response_schema=MockInterviewAnswer)
    answer = (
        raw if isinstance(raw, MockInterviewAnswer) else MockInterviewAnswer.model_validate(raw)
    )
    return {"pending_answer": answer.text.strip(), "follow_up_used": True}


async def evaluate_answer(
    state: MockInterviewState,
    runtime: Runtime[ResearchRunContext],
) -> MockInterviewState:
    questions = _questions(state)
    idx = int(state.get("question_index") or 0)
    question = questions[idx]
    answer = (state.get("pending_answer") or "").strip()
    if not answer:
        return _fail(MockInterviewFailure(code="evaluate_failed", message="empty answer"))
    is_follow_up = bool(state.get("follow_up_used"))
    try:
        evaluation = _evaluator(runtime).evaluate_turn(
            question=question,
            answer=answer,
            evidence_snippets=dict(state.get("evidence_snippets") or {}),
            language=_language(state),
            is_follow_up=is_follow_up,
        )
        evaluation = validate_turn_evaluation(evaluation, answer=answer)
    except ValueError as exc:
        return _fail(MockInterviewFailure(code="evaluate_failed", message=str(exc)))
    patch: MockInterviewState = {
        "turn_evaluations": [evaluation.model_dump(mode="json")],
        "follow_up_prompt": None if is_follow_up else evaluation.follow_up_prompt,
    }
    if is_follow_up:
        patch["follow_up_prompt"] = None
    return patch


def route_after_evaluate(state: MockInterviewState) -> RouteAfterEval:
    if state.get("failure"):
        return "advance_turn"
    if state.get("follow_up_prompt") and not state.get("follow_up_used"):
        return "ask_follow_up"
    return "advance_turn"


async def advance_turn(
    state: MockInterviewState,
    runtime: Runtime[ResearchRunContext],
) -> MockInterviewState:
    _ = runtime
    if state.get("failure"):
        return {}
    return {
        "question_index": int(state.get("question_index") or 0) + 1,
        "follow_up_used": False,
        "follow_up_prompt": None,
        "pending_answer": "",
    }


def route_after_advance(state: MockInterviewState) -> RouteAfterAdvance:
    if state.get("failure"):
        return "finalize"
    idx = int(state.get("question_index") or 0)
    if idx < len(_questions(state)):
        return "ask_question"
    return "finalize"


async def finalize_report(
    state: MockInterviewState,
    runtime: Runtime[ResearchRunContext],
) -> MockInterviewState:
    if state.get("failure"):
        return {"mock_interview_complete": True}
    raw_evals = state.get("turn_evaluations") or []
    evaluations = [TurnEvaluation.model_validate(row) for row in raw_evals]
    weak = weak_spots_from_evaluations(evaluations)
    opportunity = (state.get("opportunity_title") or "Opportunity").strip() or "Opportunity"
    store = _store(runtime)
    ctx = runtime.context
    session_raw = state.get("session_id")
    session_id = uuid.UUID(session_raw) if session_raw else None
    try:
        doc_ids = await store.save_weak_spots(
            workspace_id=ctx.workspace_id,
            opportunity_title=opportunity,
            weak_spots=weak,
            session_id=session_id,
        )
    except OSError as exc:
        return _fail(MockInterviewFailure(code="persist_failed", message=str(exc)))
    report = build_final_report(
        language=_language(state),
        opportunity_title=opportunity,
        evaluations=evaluations,
        weak_spots=weak,
        saved_doc_ids=doc_ids,
        study_offers=[],
        question_count=len(_questions(state)),
    )
    offers = store.study_brief_offers(
        opportunity_title=opportunity,
        priorities=list(report.priorities),
    )
    report = report.model_copy(update={"study_brief_offers": offers})
    return {
        "final_report": report.model_dump(mode="json"),
        "mock_interview_complete": True,
    }
