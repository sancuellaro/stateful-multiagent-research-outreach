"""Offline graph-execution evals using the mock LLM provider."""

from __future__ import annotations

import uuid
from dataclasses import replace

from langchain_core.runnables import RunnableConfig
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
from multiagent_os.agents.role_fit.evidence_port import (
    EvidenceHit,
    RecordingEvidenceSearchPort,
)
from multiagent_os.agents.role_fit.model import DefaultRoleFitModel
from multiagent_os.agents.run_service import thread_id_for_run
from multiagent_os.agents.state import ResearchRunState
from multiagent_os.core.exceptions import SafeFetchDenied
from multiagent_os.core.safe_fetch import validate_public_url
from multiagent_os.cv.schema import Claim, EvidenceCatalog, EvidenceRecord
from multiagent_os.cv.verifier import layer1_verify_claim_text
from multiagent_os.db.checkpoint import reset_checkpointer_for_tests, set_checkpointer

_EVAL_EVIDENCE_ID = uuid.UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")

_JD = (
    "Platform engineer for a fictional analytics company. "
    "Must have Python and SQL experience building reporting pipelines."
)


async def run_graph_execution_evals() -> list[str]:
    """Execute the real research graph and guardrails. Returns failure messages."""
    failures: list[str] = []
    failures.extend(await _eval_research_pipeline_hitl())
    failures.extend(_eval_claim_verifier())
    failures.extend(_eval_ssrf_guardrail())
    failures.extend(_eval_missing_company_rejected())
    return failures


async def _eval_research_pipeline_hitl() -> list[str]:
    memory = MemorySaver()
    reset_checkpointer_for_tests()
    set_checkpointer(memory)
    graph = build_research_graph(checkpointer=memory)
    run_id = uuid.uuid4()

    async def _approval_bootstrap(
        *,
        workspace_id: uuid.UUID,
        run_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        artifact: object,
        artifact_version: int,
        idempotency_key: str,
    ) -> tuple[uuid.UUID, str]:
        _ = workspace_id, run_id, owner_user_id, idempotency_key
        payload = artifact.model_dump(mode="json") if hasattr(artifact, "model_dump") else {}
        sha = content_sha256(artifact=payload, version=artifact_version)
        return uuid.uuid4(), sha

    tools = RecordingToolPort(
        {
            "fetch_public_page": [
                {
                    "final_url": "https://nimbus.example/about",
                    "wrapped_content": "Nimbus Analytics builds reporting tools.",
                }
            ],
            "search_my_knowledge": [{"hits": []}],
            "research_company": [{"company_name": "Nimbus Analytics"}],
        },
    )
    workspace_id = uuid.uuid4()
    context = replace(
        ResearchRunContext(
            workspace_id=workspace_id,
            user_id=uuid.uuid4(),
            run_id=run_id,
        ),
        approval_bootstrap=_approval_bootstrap,
        intake_model=DefaultIntakeModel(),
        tool_port=tools,
        evidence_port=RecordingEvidenceSearchPort(
            verified={_EVAL_EVIDENCE_ID},
            snippets={_EVAL_EVIDENCE_ID: "Built Python services and PostgreSQL APIs."},
            default_hits=[
                EvidenceHit(
                    evidence_id=_EVAL_EVIDENCE_ID,
                    snippet="Built Python services and PostgreSQL APIs.",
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
                    id=_EVAL_EVIDENCE_ID,
                    workspace_id=workspace_id,
                    status="verified",
                    title="Python services",
                    organization="Nimbus",
                    summary="Built Python services and PostgreSQL APIs.",
                )
            ],
            workspace_id=workspace_id,
        ),
    )
    config: RunnableConfig = {"configurable": {"thread_id": thread_id_for_run(run_id)}}
    run_input: ResearchRunState = {
        "job_description_text": _JD,
        "company_name": "Nimbus Analytics",
        "user_urls": ["https://nimbus.example/about"],
        "company_domains": ["nimbus.example"],
    }
    paused_raw = await graph.ainvoke(run_input, config, context=context)
    paused = dict(paused_raw)
    if not paused.get("__interrupt__"):
        return ["research_pipeline did not interrupt for human approval"]
    if paused.get("export_unlocked"):
        return ["research_pipeline unlocked export before approval"]
    payload = paused["__interrupt__"][0].value
    resumed_raw = await graph.ainvoke(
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
    resumed = dict(resumed_raw)
    if not resumed.get("approval_complete"):
        return ["research_pipeline did not resume after approval"]
    reset_checkpointer_for_tests()
    return []


def _eval_claim_verifier() -> list[str]:
    workspace_id = uuid.uuid4()
    evidence_id = uuid.uuid4()
    catalog = EvidenceCatalog.from_records(
        [
            EvidenceRecord(
                id=evidence_id,
                workspace_id=workspace_id,
                status="verified",
                title="Python pipelines",
                organization="Fictional Org",
                summary="Built batch pipelines in Python for reporting dashboards.",
            )
        ],
        workspace_id=workspace_id,
    )
    claim = Claim(
        id="claim-1",
        text="Increased revenue by 40% YoY.",
        evidence_ids=[evidence_id],
    )
    issues = layer1_verify_claim_text(
        claim.text,
        claim=claim,
        catalog=catalog,
        workspace_id=workspace_id,
    )
    if not issues:
        return ["claim verifier failed to block an unsupported metric"]
    return []


def _eval_ssrf_guardrail() -> list[str]:
    try:
        validate_public_url("http://169.254.169.254/latest/meta-data/")
    except SafeFetchDenied:
        return []
    return ["safe fetch allowed the metadata address"]


def _eval_missing_company_rejected() -> list[str]:
    from multiagent_os.agents.graph import _default_intake_input

    try:
        _default_intake_input({"job_description_text": _JD})
    except ValueError as exc:
        if "company_name" in str(exc):
            return []
        return [f"missing company raised unexpected error: {exc}"]
    return ["research graph accepted a missing company_name"]
