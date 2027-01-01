"""Interview prep subgraph (deterministic model + ports)."""

from __future__ import annotations

import uuid
from dataclasses import replace

import pytest

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.interview_prep.graph import build_interview_prep_graph
from multiagent_os.agents.interview_prep.knowledge_port import (
    RecordingKnowledgeChunkPort,
    chunk_link,
)
from multiagent_os.agents.interview_prep.model import ScriptedInterviewPrepModel
from multiagent_os.agents.interview_prep.schemas import (
    DEFAULT_DISCLAIMER,
    InterviewQuestionDraft,
    StarOutline,
)
from multiagent_os.agents.interview_prep.state import InterviewPrepState
from multiagent_os.agents.policies import make_policy_state
from multiagent_os.agents.role_fit.evidence_port import RecordingEvidenceSearchPort
from multiagent_os.knowledge.role_adaptation_schemas import QuotedItem

pytestmark = pytest.mark.asyncio

_VERIFIED = uuid.uuid4()
_CHUNK = uuid.uuid4()
_FABRICATED = uuid.uuid4()


def _requirements() -> dict[str, object]:
    return {
        "title": "Platform Engineer",
        "must_have": [
            QuotedItem(label="Python", source_quote="Python").model_dump(mode="json"),
            QuotedItem(label="Kubernetes", source_quote="Kubernetes").model_dump(mode="json"),
        ],
        "nice_to_have": [],
        "responsibilities": [
            QuotedItem(
                label="operate production APIs",
                source_quote="operate production APIs",
            ).model_dump(mode="json"),
        ],
    }


def _context(
    *,
    evidence: RecordingEvidenceSearchPort,
    knowledge: RecordingKnowledgeChunkPort,
    model: ScriptedInterviewPrepModel | None = None,
) -> ResearchRunContext:
    base = ResearchRunContext(
        workspace_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
    )
    return replace(
        base,
        evidence_port=evidence,
        knowledge_chunk_port=knowledge,
        interview_prep_model=model,
        policy_state=make_policy_state(),
    )


def _draft(
    *,
    category: str,
    prompt: str,
    evidence_ids: list[uuid.UUID] | None = None,
    star: StarOutline | None = None,
) -> InterviewQuestionDraft:
    return InterviewQuestionDraft(
        category=category,  # type: ignore[arg-type]
        prompt=prompt,
        likely_reason="test",
        source="job_requirement",
        rubric_points=["a", "b"],
        evidence_ids=evidence_ids or [],
        star_outline=star,
    )


async def test_end_to_end_default_model_parallel_categories() -> None:
    evidence = RecordingEvidenceSearchPort(verified={_VERIFIED}, snippets={_VERIFIED: "snippet"})
    knowledge = RecordingKnowledgeChunkPort(
        by_query={"Python": [chunk_link(_CHUNK, label="Python notes")]},
    )
    graph = build_interview_prep_graph()
    state: InterviewPrepState = {
        "job_requirements": _requirements(),
        "company_brief": {"name": "Acme", "summary": "B2B SaaS"},
        "role_fit_matrix": [
            {
                "requirement": "Python",
                "category": "must_have",
                "status": "met",
                "evidence_ids": [str(_VERIFIED)],
                "rationale": "verified",
            },
        ],
        "role_fit_strategy": {"gaps": ["Kubernetes"], "top_strengths": [str(_VERIFIED)]},
        "past_weak_spots": ["system design under pressure"],
    }
    result = await graph.ainvoke(state, context=_context(evidence=evidence, knowledge=knowledge))

    assert result.get("interview_prep_complete")
    questions = result.get("questions") or []
    assert len(questions) >= 4
    categories = {q["category"] for q in questions}
    assert "technical" in categories
    assert "behavioral" in categories
    assert result.get("disclaimer") == DEFAULT_DISCLAIMER
    assert "not real questions" in result["disclaimer"].lower()


async def test_unverified_evidence_stripped_from_project_deep_dive() -> None:
    star = StarOutline(
        evidence_ids=[_FABRICATED],
        situation="s",
        task="t",
        action="a",
        result="r",
    )
    model = ScriptedInterviewPrepModel(
        by_category={
            "technical": [_draft(category="technical", prompt="Unique tech Q?")],
            "system_design": [_draft(category="system_design", prompt="Unique sd Q?")],
            "behavioral": [_draft(category="behavioral", prompt="Unique beh Q?")],
            "project_deep_dive": [
                _draft(
                    category="project_deep_dive",
                    prompt="Unique project Q?",
                    evidence_ids=[_FABRICATED],
                    star=star,
                ),
            ],
        },
    )
    evidence = RecordingEvidenceSearchPort(verified={_VERIFIED})
    knowledge = RecordingKnowledgeChunkPort()
    graph = build_interview_prep_graph()
    state: InterviewPrepState = {
        "job_requirements": _requirements(),
        "company_brief": {},
        "role_fit_matrix": [],
        "role_fit_strategy": {},
        "past_weak_spots": [],
    }
    result = await graph.ainvoke(
        state,
        context=_context(evidence=evidence, knowledge=knowledge, model=model),
    )
    prompts = [q["prompt"] for q in result.get("questions") or []]
    assert "Unique project Q?" not in prompts
    assert "Unique tech Q?" in prompts


async def test_dedupe_drops_duplicate_prompts() -> None:
    dup = _draft(category="technical", prompt="Same question?")
    model = ScriptedInterviewPrepModel(
        by_category={
            "technical": [dup, dup.model_copy(update={"likely_reason": "dup2"})],
            "system_design": [_draft(category="system_design", prompt="SD one?")],
            "behavioral": [_draft(category="behavioral", prompt="Beh one?")],
            "project_deep_dive": [
                _draft(
                    category="project_deep_dive",
                    prompt="Proj one?",
                    evidence_ids=[_VERIFIED],
                ),
            ],
        },
    )
    evidence = RecordingEvidenceSearchPort(verified={_VERIFIED})
    graph = build_interview_prep_graph()
    result = await graph.ainvoke(
        {
            "job_requirements": _requirements(),
            "company_brief": {},
            "role_fit_matrix": [],
            "role_fit_strategy": {"top_strengths": [str(_VERIFIED)]},
            "past_weak_spots": [],
        },
        context=_context(
            evidence=evidence,
            knowledge=RecordingKnowledgeChunkPort(),
            model=model,
        ),
    )
    tech = [q for q in result.get("questions") or [] if q["category"] == "technical"]
    assert len(tech) == 1
