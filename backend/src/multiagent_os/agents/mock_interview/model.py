"""Mock interview evaluator (injectable; default is deterministic)."""

from __future__ import annotations

from typing import Protocol

from multiagent_os.agents.mock_interview.rubric import (
    build_dimension,
    honesty_penalty_flags,
    quote_from_answer,
)
from multiagent_os.agents.mock_interview.schemas import (
    InterviewLanguage,
    QuestionItem,
    TurnEvaluation,
)

_FOLLOW_UP_EN = "Can you add one concrete detail or metric from your verified experience?"
_FOLLOW_UP_ES = "¿Puedes añadir un detalle concreto o métrica de tu experiencia verificada?"


class MockInterviewEvaluator(Protocol):
    def evaluate_turn(
        self,
        *,
        question: QuestionItem,
        answer: str,
        evidence_snippets: dict[str, str],
        language: InterviewLanguage,
        is_follow_up: bool,
    ) -> TurnEvaluation: ...


class DefaultMockInterviewEvaluator:
    """Conservative scoring — no inflated praise."""

    def evaluate_turn(
        self,
        *,
        question: QuestionItem,
        answer: str,
        evidence_snippets: dict[str, str],
        language: InterviewLanguage,
        is_follow_up: bool,
    ) -> TurnEvaluation:
        quote = quote_from_answer(answer) or answer.strip()[:200]
        words = len(answer.split())
        tech = 2 if words < 40 else 3 if words < 90 else 4
        clarity = 2 if words > 180 else 3 if words > 25 else 2
        markers = ("first", "then", "because", "porque")
        structure = 3 if any(m in answer.lower() for m in markers) else 2
        flags = honesty_penalty_flags(answer, evidence_snippets)
        honesty = 4 if not flags else 2 if len(flags) == 1 else 1
        dimensions = [
            build_dimension(dimension="technical_depth", score=tech, answer_quote=quote),
            build_dimension(dimension="clarity", score=clarity, answer_quote=quote),
            build_dimension(dimension="structure", score=structure, answer_quote=quote),
            build_dimension(
                dimension="honesty",
                score=honesty,
                answer_quote=quote,
                note="; ".join(flags),
            ),
        ]
        follow_up = None
        if not is_follow_up and min(tech, clarity) <= 2:
            follow_up = _FOLLOW_UP_ES if language == "es" else _FOLLOW_UP_EN
        return TurnEvaluation(
            question_id=question.question_id,
            answer_quote=quote,
            dimensions=dimensions,
            follow_up_prompt=follow_up,
        )


class ScriptedMockInterviewEvaluator:
    def __init__(self, *, turns: dict[str, TurnEvaluation] | None = None) -> None:
        self._turns = turns or {}

    def evaluate_turn(
        self,
        *,
        question: QuestionItem,
        answer: str,
        evidence_snippets: dict[str, str],
        language: InterviewLanguage,
        is_follow_up: bool,
    ) -> TurnEvaluation:
        _ = answer, evidence_snippets, language, is_follow_up
        if question.question_id in self._turns:
            return self._turns[question.question_id]
        return DefaultMockInterviewEvaluator().evaluate_turn(
            question=question,
            answer=answer,
            evidence_snippets=evidence_snippets,
            language=language,
            is_follow_up=is_follow_up,
        )
