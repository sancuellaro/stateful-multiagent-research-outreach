"""Interview prep dedupe helpers."""

from __future__ import annotations

import uuid

from multiagent_os.agents.interview_prep.quality import dedupe_questions
from multiagent_os.agents.interview_prep.schemas import InterviewQuestionDraft

_EID = uuid.uuid4()


def test_dedupe_normalizes_prompt_text() -> None:
    a = InterviewQuestionDraft(
        category="technical",
        prompt="Explain Python?",
        likely_reason="x",
        source="job_requirement",
        rubric_points=["a"],
    )
    b = InterviewQuestionDraft(
        category="technical",
        prompt="explain python",
        likely_reason="y",
        source="job_requirement",
        rubric_points=["b"],
        evidence_ids=[_EID],
    )
    out = dedupe_questions([a, b])
    assert len(out) == 1
