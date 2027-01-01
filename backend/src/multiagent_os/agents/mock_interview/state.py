"""Mock interview LangGraph state."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class MockInterviewState(TypedDict, total=False):
    language: str
    opportunity_title: str
    session_id: str | None
    questions: list[dict[str, Any]]
    evidence_snippets: dict[str, str]
    question_index: int
    follow_up_prompt: str | None
    follow_up_used: bool
    pending_answer: str
    turn_evaluations: Annotated[list[dict[str, Any]], operator.add]
    mock_interview_complete: bool
    final_report: dict[str, Any]
    failure: dict[str, Any]
