"""Child graphs checkpoint under the parent thread and resume after a restart."""

from __future__ import annotations

import uuid
from dataclasses import replace

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command, interrupt

from multiagent_os.agents.approval.content_hash import content_sha256
from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.graph import build_research_graph
from multiagent_os.agents.intake_research import nodes as intake_nodes
from multiagent_os.agents.intake_research.model import DefaultIntakeModel
from multiagent_os.agents.intake_research.tools import RecordingToolPort
from multiagent_os.agents.outreach.model import DefaultOutreachModel
from multiagent_os.agents.outreach.tools import RecordingOutreachToolPort
from multiagent_os.agents.policies import make_policy_state
from multiagent_os.agents.role_fit.evidence_port import EvidenceHit, RecordingEvidenceSearchPort
from multiagent_os.agents.role_fit.model import DefaultRoleFitModel
from multiagent_os.agents.run_service import thread_id_for_run
from multiagent_os.agents.runner import checkpoint_graph_input
from multiagent_os.agents.state import ResearchRunState
from multiagent_os.cv.schema import EvidenceCatalog, EvidenceRecord
from multiagent_os.db.checkpoint import reset_checkpointer_for_tests

pytestmark = pytest.mark.asyncio

_EVIDENCE_ID = uuid.UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
_RUN_INPUT: ResearchRunState = {
    "job_description_text": "Engineer role\nPython required.",
    "company_name": "Acme",
    "user_urls": ["https://acme.com/about"],
    "company_domains": ["acme.com"],
}


@pytest.fixture(autouse=True)
def _reset_cp() -> None:
    reset_checkpointer_for_tests()
    yield
    reset_checkpointer_for_tests()


def _context(*, run_id: uuid.UUID, workspace_id: uuid.UUID) -> ResearchRunContext:
    async def _approval_bootstrap(
        *,
        workspace_id: uuid.UUID,
        run_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        artifact: object,
        artifact_version: int,
        idempotency_key: str,
    ) -> tuple[uuid.UUID, str]:
        sha = content_sha256(
            artifact=artifact.model_dump(mode="json"),  # type: ignore[attr-defined]
            version=artifact_version,
        )
        return uuid.uuid4(), sha

    return replace(
        ResearchRunContext(
            workspace_id=workspace_id,
            user_id=uuid.uuid4(),
            run_id=run_id,
        ),
        approval_bootstrap=_approval_bootstrap,
        intake_model=DefaultIntakeModel(),
        tool_port=RecordingToolPort(
            {
                "fetch_public_page": [
                    {"final_url": "https://acme.com/about", "wrapped_content": "Acme product"}
                ],
                "search_my_knowledge": [{"hits": []}],
                "research_company": [{"company_name": "Acme"}],
            },
        ),
        evidence_port=RecordingEvidenceSearchPort(
            verified={_EVIDENCE_ID},
            snippets={_EVIDENCE_ID: "Built Python services."},
            default_hits=[
                EvidenceHit(evidence_id=_EVIDENCE_ID, snippet="Built Python services."),
            ],
        ),
        role_fit_model=DefaultRoleFitModel(),
        outreach_model=DefaultOutreachModel(),
        outreach_tool_port=RecordingOutreachToolPort(),
        policy_state=make_policy_state(),
        evidence_catalog=EvidenceCatalog.from_records(
            [
                EvidenceRecord(
                    id=_EVIDENCE_ID,
                    workspace_id=workspace_id,
                    status="verified",
                    title="Python services",
                    organization="Acme",
                    summary="Built Python services.",
                )
            ],
            workspace_id=workspace_id,
        ),
    )


def _child_namespaces(memory: MemorySaver) -> set[str]:
    found: set[str] = set()
    for item in memory.list(None):
        namespace = str((item.config.get("configurable") or {}).get("checkpoint_ns") or "")
        if namespace:
            found.add(namespace.split(":", maxsplit=1)[0])
    return found


async def _finish_if_waiting(
    graph: object,
    final: ResearchRunState,
    config: dict[str, object],
    context: ResearchRunContext,
) -> ResearchRunState:
    if not final.get("__interrupt__"):
        return final
    payload = final["__interrupt__"][0].value  # type: ignore[index]
    resumed = await graph.ainvoke(  # type: ignore[attr-defined]
        Command(
            resume={
                "action": "approve",
                "content_sha256": payload["content_sha256"],
                "artifact_version": payload["artifact_version"],
            },
        ),
        config,
        context=context,
    )
    return resumed


async def test_interrupt_inside_intake_resumes_without_rerunning_finished_node(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"validate": 0, "parse": 0}
    original_validate = intake_nodes.validate_input
    original_parse = intake_nodes.parse_jd

    async def counting_validate(state, runtime):  # type: ignore[no-untyped-def]
        calls["validate"] += 1
        return await original_validate(state, runtime)

    async def interrupting_parse(state, runtime):  # type: ignore[no-untyped-def]
        calls["parse"] += 1
        interrupt({"gate": "parse_jd"})
        return await original_parse(state, runtime)

    monkeypatch.setattr(intake_nodes, "validate_input", counting_validate)
    monkeypatch.setattr(intake_nodes, "parse_jd", interrupting_parse)

    memory = MemorySaver()
    run_id = uuid.uuid4()
    workspace_id = uuid.uuid4()
    context = _context(run_id=run_id, workspace_id=workspace_id)
    config = {"configurable": {"thread_id": thread_id_for_run(run_id)}}

    graph = build_research_graph(checkpointer=memory)
    paused = await graph.ainvoke(_RUN_INPUT, config, context=context)
    assert paused.get("__interrupt__")
    assert calls == {"validate": 1, "parse": 1}
    assert "research" in _child_namespaces(memory)

    restarted = build_research_graph(checkpointer=memory)
    resumed_input = await checkpoint_graph_input(
        restarted,
        config,
        resume_payload={"gate": "continue"},
        initial=_RUN_INPUT,
    )
    final = await restarted.ainvoke(resumed_input, config, context=context)
    assert calls["validate"] == 1
    assert calls["parse"] == 2
    assert final.get("research_complete") is True
    final = await _finish_if_waiting(restarted, final, config, context)
    assert final.get("approval_complete") is True


async def test_worker_restart_mid_intake_does_not_rerun_finished_node(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"validate": 0, "parse": 0}
    original_validate = intake_nodes.validate_input
    original_parse = intake_nodes.parse_jd
    fail_once = {"armed": True}

    async def counting_validate(state, runtime):  # type: ignore[no-untyped-def]
        calls["validate"] += 1
        return await original_validate(state, runtime)

    async def crashing_parse(state, runtime):  # type: ignore[no-untyped-def]
        calls["parse"] += 1
        if fail_once["armed"]:
            fail_once["armed"] = False
            raise RuntimeError("worker died in parse_jd")
        return await original_parse(state, runtime)

    monkeypatch.setattr(intake_nodes, "validate_input", counting_validate)
    monkeypatch.setattr(intake_nodes, "parse_jd", crashing_parse)

    memory = MemorySaver()
    run_id = uuid.uuid4()
    workspace_id = uuid.uuid4()
    context = _context(run_id=run_id, workspace_id=workspace_id)
    config = {"configurable": {"thread_id": thread_id_for_run(run_id)}}

    graph = build_research_graph(checkpointer=memory)
    with pytest.raises(RuntimeError, match="worker died in parse_jd"):
        await graph.ainvoke(_RUN_INPUT, config, context=context)
    assert calls == {"validate": 1, "parse": 1}
    assert "research" in _child_namespaces(memory)

    restarted = build_research_graph(checkpointer=memory)
    continued = await checkpoint_graph_input(
        restarted,
        config,
        resume_payload=None,
        initial=_RUN_INPUT,
    )
    assert continued is None
    final = await restarted.ainvoke(continued, config, context=context)
    assert calls["validate"] == 1
    assert calls["parse"] == 2
    assert final.get("research_complete") is True
    final = await _finish_if_waiting(restarted, final, config, context)
    assert final.get("approval_complete") is True


async def test_fresh_thread_still_starts_from_the_run_input() -> None:
    memory = MemorySaver()
    graph = build_research_graph(checkpointer=memory)
    config = {"configurable": {"thread_id": thread_id_for_run(uuid.uuid4())}}
    chosen = await checkpoint_graph_input(
        graph,
        config,
        resume_payload=None,
        initial=_RUN_INPUT,
    )
    assert chosen == _RUN_INPUT
