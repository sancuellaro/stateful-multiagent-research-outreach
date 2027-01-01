"""CV tailoring subgraph: budget selection and JD-term guardrails."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import date

import pytest
from langgraph.checkpoint.memory import MemorySaver

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.cv_tailoring.graph import build_cv_tailoring_graph
from multiagent_os.agents.cv_tailoring.items import TailoringItem
from multiagent_os.agents.cv_tailoring.model import MockCvTailoringModel
from multiagent_os.agents.cv_tailoring.selection import select_items
from multiagent_os.agents.cv_tailoring.target_analysis import analyze_target
from multiagent_os.agents.policies import make_policy_state
from multiagent_os.cv.base_cv import build_base_cv
from multiagent_os.cv.context import CvBuildContext
from multiagent_os.cv.schema import Claim, CvHeader, EvidenceCatalog, EvidenceRecord
from multiagent_os.cv.verifier import layer1_verify_claim_text
from multiagent_os.cv.verifier_judge import MockCvVerifierJudge

_WS = uuid.uuid4()
_JOB_ID = uuid.uuid4()
_E1 = uuid.uuid4()
_E2 = uuid.uuid4()


def _records() -> tuple[EvidenceRecord, EvidenceRecord]:
    return (
        EvidenceRecord(
            id=_E1,
            workspace_id=_WS,
            status="verified",
            title="Backend Engineer",
            organization="Acme",
            start_date=date(2020, 1, 1),
            end_date=date(2023, 1, 1),
            summary="Built Python APIs for payments. Owned PostgreSQL migrations.",
        ),
        EvidenceRecord(
            id=_E2,
            workspace_id=_WS,
            status="verified",
            title="Consultant",
            organization="Beta",
            start_date=date(2018, 1, 1),
            end_date=date(2019, 1, 1),
            summary="Short unrelated gardening notes.",
        ),
    )


def _base_document():
    r1, r2 = _records()
    ctx = CvBuildContext(
        workspace_id=_WS,
        header=CvHeader(full_name="Alex", email="a@example.com"),
        target_job_id=_JOB_ID,
        verified_evidence=(r1, r2),
        skills_by_evidence={_E1: ("Python", "PostgreSQL")},
    )
    return build_base_cv(ctx)


def _job_requirements() -> dict[str, object]:
    return {
        "title": "Senior Python Backend Engineer",
        "must_have": [
            {"label": "Python", "source_quote": "Python required"},
            {"label": "PostgreSQL", "source_quote": "PostgreSQL"},
        ],
        "nice_to_have": [],
        "responsibilities": [],
    }


def _context(*, model: MockCvTailoringModel | None = None) -> ResearchRunContext:
    base = ResearchRunContext(
        workspace_id=_WS,
        user_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        policy_state=make_policy_state(),
    )
    return replace(
        base,
        cv_tailoring_model=model or MockCvTailoringModel(),
        cv_verifier_judge=MockCvVerifierJudge(),
    )


def test_selection_respects_length_budget() -> None:
    analysis = analyze_target(_job_requirements())
    items = []
    for i in range(12):
        text = f"Python PostgreSQL payments workstream {i}."
        items.append(
            TailoringItem(
                item_id=f"item-{i}",
                kind="experience_bullet",
                claim_id=f"c{i}",
                text=text,
                evidence_ids=(_E1,),
                char_cost=len(text),
                section_priority=3,
            ),
        )
    decisions, included = select_items(items, analysis, char_budget=650)
    excluded = [d for d in decisions if not d.included]
    assert included
    assert any(d.reason == "length_budget" for d in excluded)
    total_chars = sum(next(it.char_cost for it in items if it.item_id == iid) for iid in included)
    assert total_chars <= 400


def test_jd_term_without_evidence_fails_verification() -> None:
    catalog = EvidenceCatalog.from_records(list(_records()), workspace_id=_WS)
    claim = Claim(
        id="c1",
        text="Delivered Python services with kubernetes production experience",
        evidence_ids=[_E1],
    )
    issues = layer1_verify_claim_text(
        claim.text,
        claim=claim,
        catalog=catalog,
        workspace_id=_WS,
        jd_keywords=["kubernetes", "python"],
    )
    assert any("technology_without_evidence:kubernetes" in issue for issue in issues)
    assert not any("python" in issue for issue in issues)


@pytest.mark.asyncio
async def test_tailoring_subgraph_rejects_invented_jd_term_then_recovers() -> None:
    graph = build_cv_tailoring_graph(checkpointer=MemorySaver())
    doc = _base_document()
    r1, r2 = _records()
    initial = {
        "job_requirements": _job_requirements(),
        "base_document": doc.model_dump(mode="json"),
        "evidence_catalog": [r.model_dump(mode="json") for r in (r1, r2)],
        "char_budget": 5000,
        "require_hitl_interrupt": False,
    }
    result = await graph.ainvoke(
        initial,
        {"configurable": {"thread_id": str(uuid.uuid4())}},
        context=_context(model=MockCvTailoringModel(inject_jd_term="kubernetes")),
    )
    assert result.get("tailoring_complete") is True
    assert result.get("verifier_passed") is True
    tailored = result.get("tailored_document") or {}
    text_blob = str(tailored)
    assert "kubernetes" not in text_blob.lower()
