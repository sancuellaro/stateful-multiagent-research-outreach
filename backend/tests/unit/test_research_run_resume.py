"""Simulate worker kill: resume from checkpoint without duplicate side effects."""

from __future__ import annotations

import uuid
from dataclasses import replace

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from multiagent_os.agents.approval.content_hash import content_sha256
from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.graph import build_research_graph
from multiagent_os.agents.intake_research.model import DefaultIntakeModel
from multiagent_os.agents.intake_research.tools import RecordingToolPort
from multiagent_os.agents.outreach.model import DefaultOutreachModel
from multiagent_os.agents.outreach.tools import RecordingOutreachToolPort
from multiagent_os.agents.policies import make_policy_state
from multiagent_os.agents.role_fit.evidence_port import EvidenceHit, RecordingEvidenceSearchPort
from multiagent_os.agents.role_fit.model import DefaultRoleFitModel
from multiagent_os.agents.run_service import thread_id_for_run
from multiagent_os.agents.state import ResearchRunState
from multiagent_os.cv.schema import EvidenceCatalog, EvidenceRecord
from multiagent_os.db.checkpoint import reset_checkpointer_for_tests, set_checkpointer

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _reset_cp() -> None:
    reset_checkpointer_for_tests()
    yield
    reset_checkpointer_for_tests()


async def test_kill_mid_run_resumes_without_repeating_side_effects() -> None:
    memory = MemorySaver()
    set_checkpointer(memory)
    graph = build_research_graph(checkpointer=memory)

    run_id = uuid.uuid4()
    tools = RecordingToolPort(
        {
            "fetch_public_page": [
                {"final_url": "https://acme.com/about", "wrapped_content": "Acme product"}
            ],
            "search_my_knowledge": [{"hits": []}],
            "research_company": [{"company_name": "Acme"}],
        },
    )
    workspace_id = uuid.uuid4()
    user_id = uuid.uuid4()

    async def _approval_bootstrap(
        *,
        workspace_id: uuid.UUID,
        run_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        artifact,
        artifact_version: int,
        idempotency_key: str,
    ):
        sha = content_sha256(artifact=artifact.model_dump(mode="json"), version=artifact_version)
        return uuid.uuid4(), sha

    base_ctx = ResearchRunContext(
        workspace_id=workspace_id,
        user_id=user_id,
        run_id=run_id,
    )
    context = replace(
        base_ctx,
        approval_bootstrap=_approval_bootstrap,
        intake_model=DefaultIntakeModel(),
        tool_port=tools,
        evidence_port=RecordingEvidenceSearchPort(
            verified={uuid.UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")},
            snippets={
                uuid.UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"): "Built Python services.",
            },
            default_hits=[
                EvidenceHit(
                    evidence_id=uuid.UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
                    snippet="Built Python services.",
                )
            ],
        ),
        role_fit_model=DefaultRoleFitModel(),
        outreach_model=DefaultOutreachModel(),
        outreach_tool_port=RecordingOutreachToolPort(),
        policy_state=make_policy_state(),
        evidence_catalog=EvidenceCatalog.from_records(
            [
                EvidenceRecord(
                    id=uuid.UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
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
    config = {"configurable": {"thread_id": thread_id_for_run(run_id)}}
    run_input: ResearchRunState = {
        "job_description_text": "Engineer role\nPython required.",
        "company_name": "Acme",
        "user_urls": ["https://acme.com/about"],
        "company_domains": ["acme.com"],
    }

    partial = await graph.ainvoke(
        run_input,
        config,
        context=context,
        interrupt_after=["research"],
    )
    tokens_after_kill = list(partial.get("side_effect_tokens") or [])
    assert tokens_after_kill == [f"research:{run_id}"]

    # Simulate new worker process with same checkpointer (durability).
    graph2 = build_research_graph(checkpointer=memory)
    final = await graph2.ainvoke(None, config, context=context)
    if final.get("__interrupt__"):
        interrupt_bundle = final["__interrupt__"][0]
        payload = interrupt_bundle.value
        final = await graph2.ainvoke(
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

    all_tokens = list(final.get("side_effect_tokens") or [])
    assert all_tokens.count(f"research:{run_id}") == 1
    assert final.get("outreach_complete") is True
    assert final.get("approval_complete") is True
    assert len(all_tokens) == 3
