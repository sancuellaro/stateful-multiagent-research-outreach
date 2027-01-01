"""Role-fit subgraph tests (scripted model + recording evidence port)."""

from __future__ import annotations

import uuid
from dataclasses import replace

import pytest

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.policies import make_policy_state
from multiagent_os.agents.role_fit.evidence_port import EvidenceHit, RecordingEvidenceSearchPort
from multiagent_os.agents.role_fit.graph import build_role_fit_graph
from multiagent_os.agents.role_fit.model import ScriptedRoleFitModel
from multiagent_os.agents.role_fit.schemas import AssessRowDraft
from multiagent_os.agents.role_fit.state import RoleFitState
from multiagent_os.knowledge.role_adaptation_schemas import QuotedItem

pytestmark = pytest.mark.asyncio

_VERIFIED = uuid.uuid4()
_FABRICATED = uuid.uuid4()


def _requirements(
    *,
    extra_must: list[QuotedItem] | None = None,
    work_auth: QuotedItem | None = None,
) -> dict[str, object]:
    must = [
        QuotedItem(label="Python", source_quote="Python"),
        *(extra_must or []),
    ]
    payload: dict[str, object] = {
        "title": "Backend Engineer",
        "must_have": [m.model_dump(mode="json") for m in must],
        "nice_to_have": [],
        "responsibilities": [],
    }
    if work_auth:
        payload["work_authorization"] = work_auth.model_dump(mode="json")
    return payload


def _context(
    *,
    port: RecordingEvidenceSearchPort,
    model: ScriptedRoleFitModel,
) -> ResearchRunContext:
    base = ResearchRunContext(
        workspace_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
    )
    return replace(base, evidence_port=port, role_fit_model=model, policy_state=make_policy_state())


def _port_for_labels(labels: list[str]) -> RecordingEvidenceSearchPort:
    hits: dict[str, list[EvidenceHit]] = {}
    snippets: dict[uuid.UUID, str] = {}
    for label in labels:
        token = label.split()[0].lower() if label.split() else "skill"
        hits[label] = [
            EvidenceHit(evidence_id=_VERIFIED, snippet=f"Deep experience with {token} systems"),
        ]
        snippets[_VERIFIED] = hits[label][0].snippet
    return RecordingEvidenceSearchPort(
        hits_by_query=hits,
        verified={_VERIFIED},
        snippets=snippets,
    )


async def test_fabricated_evidence_id_stripped_to_gap() -> None:
    port = _port_for_labels(["Python"])
    model = ScriptedRoleFitModel(
        assess_overrides={
            "Python": AssessRowDraft(
                key="Python",
                status="met",
                evidence_ids=[_FABRICATED],
                rationale="Model claims met with invented id.",
            ),
        },
    )
    graph = build_role_fit_graph()
    state: RoleFitState = {"job_requirements": _requirements()}
    result = await graph.ainvoke(state, context=_context(port=port, model=model))

    matrix = result.get("assess_rows") or []
    python_row = next(r for r in matrix if r["requirement"] == "Python")
    assert python_row["status"] == "gap"
    assert python_row["evidence_ids"] == []
    assert str(_FABRICATED) not in str(result.get("verified_evidence_ids") or [])


async def test_parallel_retrieval_merges_rows_via_reducer() -> None:
    labels = ["Python", "PostgreSQL", "Kubernetes"]
    port = _port_for_labels(labels)
    model = ScriptedRoleFitModel()
    graph = build_role_fit_graph()
    req = _requirements(
        extra_must=[
            QuotedItem(label="PostgreSQL", source_quote="PostgreSQL"),
            QuotedItem(label="Kubernetes", source_quote="Kubernetes"),
        ],
    )
    result = await graph.ainvoke(
        {"job_requirements": req},
        context=_context(port=port, model=model),
    )
    merged = {row["requirement"] for row in result.get("matrix_rows") or []}
    assert merged == set(labels)
    assert len(port.search_calls) == len(labels)


async def test_skip_recommendation_on_hard_blocker() -> None:
    auth = QuotedItem(
        label="US work authorization required",
        source_quote="Must be authorized to work in the US",
    )
    port = RecordingEvidenceSearchPort(
        hits_by_query={"Python": [EvidenceHit(evidence_id=_VERIFIED, snippet="Python APIs")]},
        verified={_VERIFIED},
        snippets={_VERIFIED: "Python APIs"},
    )
    model = ScriptedRoleFitModel()
    graph = build_role_fit_graph()
    result = await graph.ainvoke(
        {"job_requirements": _requirements(work_auth=auth)},
        context=_context(port=port, model=model),
    )
    strategy = result.get("strategy") or {}
    assert strategy.get("recommendation") == "skip"
    assert auth.label in (strategy.get("gaps") or [])
