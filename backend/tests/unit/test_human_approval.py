"""Human approval interrupt, service decisions, and resume."""

from __future__ import annotations

import uuid
from dataclasses import replace

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from multiagent_os.agents.approval.content_hash import content_sha256
from multiagent_os.agents.approval.schemas import ApprovalDecision, OutreachArtifact
from multiagent_os.agents.approval.service import (
    submit_approval_decision,
)
from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.human_approval import human_approval
from multiagent_os.agents.policies import make_policy_state
from multiagent_os.agents.state import ResearchRunState
from multiagent_os.core.exceptions import ConflictError, ForbiddenError
from multiagent_os.db.models import AgentRun, Approval

pytestmark = pytest.mark.asyncio


def _artifact() -> OutreachArtifact:
    return OutreachArtifact(
        channel="email",
        language="en",
        subject="Hello",
        body="Short outreach body about Acme payments APIs.",
        recipient_type="recruiter",
    )


def _decision(
    *, action: str = "approve", artifact: OutreachArtifact | None = None, version: int = 1
) -> dict:
    art = artifact or _artifact()
    sha = content_sha256(artifact=art.model_dump(mode="json"), version=version)
    base = {
        "action": action,
        "content_sha256": sha,
        "artifact_version": version,
    }
    if action == "reject":
        base["reject_reason"] = "Not a fit"
    return base


@pytest.fixture
def approval_store() -> dict[str, Approval]:
    return {}


@pytest.fixture
def bootstrap_factory(approval_store):
    async def _bootstrap(
        *,
        workspace_id: uuid.UUID,
        run_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        artifact: OutreachArtifact,
        artifact_version: int,
        idempotency_key: str,
    ) -> tuple[uuid.UUID, str]:
        aid = uuid.uuid4()
        sha = content_sha256(artifact=artifact.model_dump(mode="json"), version=artifact_version)
        approval_store[idempotency_key] = Approval(
            id=aid,
            workspace_id=workspace_id,
            agent_run_id=run_id,
            owner_user_id=owner_user_id,
            subject_type="outreach_draft",
            subject_id=run_id,
            artifact_type="outreach_draft",
            artifact_version=artifact_version,
            content_sha256=sha,
            artifact_json=artifact.model_dump(mode="json"),
            status="pending",
            idempotency_key=idempotency_key,
        )
        return aid, sha

    return _bootstrap


def _ctx(run_id: uuid.UUID, *, bootstrap) -> ResearchRunContext:
    base = ResearchRunContext(
        workspace_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        run_id=run_id,
        policy_state=make_policy_state(),
    )
    return replace(base, approval_bootstrap=bootstrap)


async def test_human_approval_pause_and_resume(bootstrap_factory) -> None:
    run_id = uuid.uuid4()
    ctx = _ctx(run_id, bootstrap=bootstrap_factory)
    builder = StateGraph(ResearchRunState, context_schema=ResearchRunContext)
    builder.add_node("human_approval", human_approval)
    builder.add_edge(START, "human_approval")
    builder.add_edge("human_approval", END)
    graph = builder.compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": str(run_id)}}
    initial: ResearchRunState = {
        "research_complete": True,
        "fit_complete": True,
        "outreach_complete": True,
        "outreach_approval_artifact": _artifact().model_dump(mode="json"),
        "outreach_approval_version": 1,
    }
    paused = await graph.ainvoke(initial, config, context=ctx)
    assert paused.get("__interrupt__")
    decision = _decision()
    resumed = await graph.ainvoke(Command(resume=decision), config, context=ctx)
    assert resumed.get("export_unlocked") is True
    assert resumed.get("approval_complete") is True


async def test_human_approval_idempotent_ensure_on_resume(
    bootstrap_factory, approval_store
) -> None:
    run_id = uuid.uuid4()
    ctx = _ctx(run_id, bootstrap=bootstrap_factory)
    builder = StateGraph(ResearchRunState, context_schema=ResearchRunContext)
    builder.add_node("human_approval", human_approval)
    builder.add_edge(START, "human_approval")
    builder.add_edge("human_approval", END)
    graph = builder.compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": str(run_id)}}
    initial: ResearchRunState = {
        "research_complete": True,
        "fit_complete": True,
        "outreach_complete": True,
        "outreach_approval_artifact": _artifact().model_dump(mode="json"),
        "outreach_approval_version": 1,
    }
    await graph.ainvoke(initial, config, context=ctx)
    before = len(approval_store)
    await graph.ainvoke(Command(resume=_decision()), config, context=ctx)
    assert len(approval_store) == before


async def test_process_restart_resume_same_thread(bootstrap_factory) -> None:
    run_id = uuid.uuid4()
    ctx = _ctx(run_id, bootstrap=bootstrap_factory)
    checkpointer = MemorySaver()
    builder = StateGraph(ResearchRunState, context_schema=ResearchRunContext)
    builder.add_node("human_approval", human_approval)
    builder.add_edge(START, "human_approval")
    builder.add_edge("human_approval", END)
    graph = builder.compile(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": str(run_id)}}
    initial: ResearchRunState = {
        "outreach_approval_artifact": _artifact().model_dump(mode="json"),
        "outreach_approval_version": 1,
    }
    await graph.ainvoke(initial, config, context=ctx)
    graph2 = builder.compile(checkpointer=checkpointer)
    done = await graph2.ainvoke(Command(resume=_decision()), config, context=ctx)
    assert done.get("export_unlocked") is True


async def test_reject_path_unlocks_false(bootstrap_factory) -> None:
    run_id = uuid.uuid4()
    ctx = _ctx(run_id, bootstrap=bootstrap_factory)
    builder = StateGraph(ResearchRunState, context_schema=ResearchRunContext)
    builder.add_node("human_approval", human_approval)
    builder.add_edge(START, "human_approval")
    builder.add_edge("human_approval", END)
    graph = builder.compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": str(run_id)}}
    initial: ResearchRunState = {
        "outreach_approval_artifact": _artifact().model_dump(mode="json"),
        "outreach_approval_version": 1,
    }
    await graph.ainvoke(initial, config, context=ctx)
    done = await graph.ainvoke(Command(resume=_decision(action="reject")), config, context=ctx)
    assert done.get("export_unlocked") is False
    assert done.get("run_failure_code") == "approval_rejected"


class _FakeSession:
    def __init__(self, approval: Approval, run: AgentRun) -> None:
        self._approval = approval
        self._run = run
        self.added: list[object] = []

    def add(self, obj: object) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        return None


async def test_stale_hash_raises_conflict() -> None:
    ws = uuid.uuid4()
    run_id = uuid.uuid4()
    owner = uuid.uuid4()
    art = _artifact()
    sha = content_sha256(artifact=art.model_dump(mode="json"), version=1)
    approval = Approval(
        id=uuid.uuid4(),
        workspace_id=ws,
        agent_run_id=run_id,
        owner_user_id=owner,
        subject_type="outreach_draft",
        subject_id=run_id,
        artifact_type="outreach_draft",
        artifact_version=1,
        content_sha256=sha,
        artifact_json=art.model_dump(mode="json"),
        status="pending",
    )
    run = AgentRun(
        id=run_id,
        workspace_id=ws,
        graph_name="research_pipeline",
        status="waiting_approval",
        user_id=owner,
    )
    session = _FakeSession(approval, run)
    decision = ApprovalDecision(
        action="approve",
        content_sha256="0" * 64,
        artifact_version=1,
    )

    async def _scalar(stmt):  # noqa: ANN001
        return approval

    session.scalar = _scalar  # type: ignore[method-assign]

    with pytest.raises(ConflictError):
        await submit_approval_decision(
            session,  # type: ignore[arg-type]
            workspace_id=ws,
            run=run,
            approval_id=approval.id,
            decider_user_id=owner,
            decision=decision,
            company_brief={},
            verified_evidence_ids=[],
            decision_idempotency_key="idem-1",
        )


async def test_non_owner_forbidden() -> None:
    ws = uuid.uuid4()
    run_id = uuid.uuid4()
    owner = uuid.uuid4()
    other = uuid.uuid4()
    art = _artifact()
    sha = content_sha256(artifact=art.model_dump(mode="json"), version=1)
    approval = Approval(
        id=uuid.uuid4(),
        workspace_id=ws,
        agent_run_id=run_id,
        owner_user_id=owner,
        subject_type="outreach_draft",
        subject_id=run_id,
        artifact_type="outreach_draft",
        artifact_version=1,
        content_sha256=sha,
        artifact_json=art.model_dump(mode="json"),
        status="pending",
    )
    run = AgentRun(
        id=run_id,
        workspace_id=ws,
        graph_name="research_pipeline",
        status="waiting_approval",
        user_id=owner,
    )
    session = _FakeSession(approval, run)

    async def _scalar(stmt):  # noqa: ANN001
        return approval

    session.scalar = _scalar  # type: ignore[method-assign]

    decision = ApprovalDecision(
        action="approve",
        content_sha256=sha,
        artifact_version=1,
    )
    with pytest.raises(ForbiddenError):
        await submit_approval_decision(
            session,  # type: ignore[arg-type]
            workspace_id=ws,
            run=run,
            approval_id=approval.id,
            decider_user_id=other,
            decision=decision,
            company_brief={},
            verified_evidence_ids=[],
            decision_idempotency_key="idem-2",
        )


async def test_double_submit_decision_idempotent() -> None:
    ws = uuid.uuid4()
    run_id = uuid.uuid4()
    owner = uuid.uuid4()
    art = _artifact()
    sha = content_sha256(artifact=art.model_dump(mode="json"), version=1)
    approval = Approval(
        id=uuid.uuid4(),
        workspace_id=ws,
        agent_run_id=run_id,
        owner_user_id=owner,
        subject_type="outreach_draft",
        subject_id=run_id,
        artifact_type="outreach_draft",
        artifact_version=1,
        content_sha256=sha,
        artifact_json=art.model_dump(mode="json"),
        status="approved",
        decision_idempotency_key="idem-3",
    )
    run = AgentRun(
        id=run_id,
        workspace_id=ws,
        graph_name="research_pipeline",
        status="waiting_approval",
        user_id=owner,
    )
    session = _FakeSession(approval, run)

    async def _scalar(stmt):  # noqa: ANN001
        return approval

    session.scalar = _scalar  # type: ignore[method-assign]

    decision = ApprovalDecision(action="approve", content_sha256=sha, artifact_version=1)
    result = await submit_approval_decision(
        session,  # type: ignore[arg-type]
        workspace_id=ws,
        run=run,
        approval_id=approval.id,
        decider_user_id=owner,
        decision=decision,
        company_brief={},
        verified_evidence_ids=[],
        decision_idempotency_key="idem-3",
    )
    assert result.idempotent_replay is True
    assert len(session.added) == 0
