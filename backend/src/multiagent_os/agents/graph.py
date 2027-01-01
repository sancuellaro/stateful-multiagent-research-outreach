"""Parent research graph with deterministic supervisor routing."""

from __future__ import annotations

from typing import Literal

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.human_approval import human_approval
from multiagent_os.agents.intake_research.graph import build_intake_research_graph
from multiagent_os.agents.intake_research.state import IntakeResearchState
from multiagent_os.agents.outreach.graph import build_outreach_graph
from multiagent_os.agents.outreach.schemas import OutreachChannel, OutreachLanguage, RecipientType
from multiagent_os.agents.outreach.state import OutreachState
from multiagent_os.agents.policies import add_policy_node
from multiagent_os.agents.progress import emit_run_progress
from multiagent_os.agents.role_fit.graph import build_role_fit_graph
from multiagent_os.agents.role_fit.state import RoleFitState
from multiagent_os.agents.state import ResearchRunState
from multiagent_os.prompts.registry import get as get_prompt

_PIPELINE_AGENT = "research_pipeline"

GRAPH_NAME = "research_pipeline"

Route = Literal["research", "fit", "outreach", "human_approval", "__end__"]


async def _supervisor_node(
    _state: ResearchRunState,
    _runtime: Runtime[ResearchRunContext],
) -> ResearchRunState:
    return {}


def _route_supervisor(state: ResearchRunState) -> Route:
    if not state.get("research_complete"):
        return "research"
    if not state.get("fit_complete"):
        return "fit"
    if not state.get("outreach_complete"):
        return "outreach"
    if not state.get("approval_complete"):
        return "human_approval"
    return "__end__"


def _append_side_effect(state: ResearchRunState, token: str) -> list[str]:
    tokens = list(state.get("side_effect_tokens") or [])
    if token not in tokens:
        tokens.append(token)
    return tokens


def _default_intake_input(state: ResearchRunState) -> IntakeResearchState:
    jd = str(state.get("job_description_text") or "").strip()
    company = str(state.get("company_name") or "").strip()
    if len(jd) < 20:
        msg = "job_description_text is required and must be at least 20 characters"
        raise ValueError(msg)
    if not company:
        msg = "company_name is required"
        raise ValueError(msg)
    urls = [str(url).strip() for url in (state.get("user_urls") or []) if str(url).strip()]
    domains = [
        str(domain).strip()
        for domain in (state.get("company_domains") or [])
        if str(domain).strip()
    ]
    return {
        "job_description_text": jd,
        "company_name": company,
        "user_urls": urls,
        "company_domains": domains,
    }


async def _research_subgraph(
    state: ResearchRunState,
    runtime: Runtime[ResearchRunContext],
    config: RunnableConfig,
    *,
    checkpointer: BaseCheckpointSaver[str] | None,
) -> ResearchRunState:
    if state.get("research_complete"):
        return {}
    ctx = runtime.context
    emit_run_progress(phase="research", status="started", node="research")
    token = f"research:{ctx.run_id}"
    _ = get_prompt("research_supervisor")
    intake_graph = build_intake_research_graph(checkpointer=checkpointer)
    intake_result = await intake_graph.ainvoke(
        _default_intake_input(state),
        config,
        context=ctx,
    )
    failure = intake_result.get("failure")
    summary = "intake-research-complete"
    if failure:
        summary = f"intake-failed:{failure.get('code')}"
    requirements = dict(intake_result.get("job_requirements") or {})
    assessed = [
        *(requirements.get("must_have") or []),
        *(requirements.get("nice_to_have") or []),
        *(requirements.get("responsibilities") or []),
    ]
    if not requirements.get("title") or not assessed:
        jd = str(state.get("job_description_text") or "").strip()
        quote = jd[:400]
        requirements = {
            "title": quote.split(".")[0][:80] or "Role",
            "must_have": [{"label": quote[:120], "source_quote": quote}],
            "nice_to_have": [],
            "responsibilities": [],
            "location_timezone_rules": [],
        }
    brief = dict(intake_result.get("company_brief") or {})
    if not brief.get("company_name"):
        from datetime import UTC, datetime

        brief = {
            "company_name": str(state.get("company_name") or "").strip(),
            "source_urls": list(state.get("user_urls") or []),
            "fetched_at": datetime.now(UTC).isoformat(),
            "cache_hit": False,
        }
    return {
        "research_complete": True,
        "research_summary": summary,
        "job_requirements": requirements,
        "company_brief": brief,
        "intake_failure": failure or {},
        "intake_unanswered": list(intake_result.get("unanswered_questions") or []),
        "side_effect_tokens": _append_side_effect(state, token),
    }


def _role_fit_input(state: ResearchRunState) -> RoleFitState:
    return {
        "job_requirements": state.get("job_requirements") or {},
    }


async def _fit_subgraph(
    state: ResearchRunState,
    runtime: Runtime[ResearchRunContext],
    config: RunnableConfig,
    *,
    checkpointer: BaseCheckpointSaver[str] | None,
) -> ResearchRunState:
    if state.get("fit_complete"):
        return {}
    ctx = runtime.context
    emit_run_progress(phase="role_fit", status="started", node="fit")
    token = f"fit:{ctx.run_id}"
    fit_graph = build_role_fit_graph(checkpointer=checkpointer)
    fit_result = await fit_graph.ainvoke(_role_fit_input(state), config, context=ctx)
    failure = fit_result.get("failure")
    strategy = fit_result.get("strategy") or {}
    summary = "role-fit-complete"
    if failure:
        summary = f"role-fit-failed:{failure.get('code')}"
    elif strategy:
        summary = f"role-fit:{strategy.get('recommendation')}"
    return {
        "fit_complete": True,
        "fit_summary": summary,
        "role_fit_matrix": list(fit_result.get("assess_rows") or []),
        "role_fit_score": fit_result.get("fit_score"),
        "role_fit_strategy": strategy,
        "role_fit_failure": failure or {},
        "side_effect_tokens": _append_side_effect(state, token),
    }


async def _verified_evidence_ids(workspace_id: object) -> list[str]:
    from sqlalchemy import select

    from multiagent_os.db.models import Evidence
    from multiagent_os.db.session import tenant_session

    async with tenant_session(workspace_id) as session:  # type: ignore[arg-type]
        rows = (
            await session.scalars(
                select(Evidence.id).where(
                    Evidence.workspace_id == workspace_id,
                    Evidence.status == "verified",
                )
            )
        ).all()
    return [str(row) for row in rows]


def _outreach_input(state: ResearchRunState) -> OutreachState:
    strategy = state.get("role_fit_strategy") or {}
    raw_strengths = strategy.get("top_strengths") or []
    strengths = raw_strengths if isinstance(raw_strengths, list) else []
    verified = [str(item) for item in strengths]
    recipient_raw = state.get("outreach_recipient_type") or "recruiter"
    channel_raw = state.get("outreach_channel") or "linkedin_note"
    language_raw = state.get("outreach_language") or "en"
    if recipient_raw == "founder":
        recipient: RecipientType = "founder"
    elif recipient_raw == "cto":
        recipient = "cto"
    else:
        recipient = "recruiter"
    if channel_raw == "dm":
        channel: OutreachChannel = "dm"
    elif channel_raw == "email":
        channel = "email"
    else:
        channel = "linkedin_note"
    language: OutreachLanguage = "es" if language_raw == "es" else "en"
    return {
        "recipient_type": recipient,
        "channel": channel,
        "language": language,
        "spanish_formality": state.get("outreach_spanish_formality"),
        "company_brief": state.get("company_brief") or {},
        "role_fit_strategy": strategy,
        "verified_evidence_ids": verified,
    }


async def _outreach_subgraph(
    state: ResearchRunState,
    runtime: Runtime[ResearchRunContext],
    config: RunnableConfig,
    *,
    checkpointer: BaseCheckpointSaver[str] | None,
) -> ResearchRunState:
    if state.get("outreach_complete"):
        return {}
    ctx = runtime.context
    emit_run_progress(phase="outreach", status="started", node="outreach")
    token = f"outreach:{ctx.run_id}"
    outreach_graph = build_outreach_graph(checkpointer=checkpointer)
    outreach_input = _outreach_input(state)
    if not outreach_input.get("verified_evidence_ids"):
        matrix_ids: list[str] = []
        for row in state.get("role_fit_matrix") or []:
            raw_ids = row.get("evidence_ids") or []
            if not isinstance(raw_ids, list):
                continue
            for evidence_id in raw_ids:
                matrix_ids.append(str(evidence_id))
        outreach_input["verified_evidence_ids"] = list(dict.fromkeys(matrix_ids))
    if not outreach_input.get("verified_evidence_ids"):
        outreach_input["verified_evidence_ids"] = await _verified_evidence_ids(ctx.workspace_id)
    result = await outreach_graph.ainvoke(outreach_input, config, context=ctx)
    failure = result.get("failure")
    summary = "outreach-drafts-saved"
    if failure:
        summary = f"outreach-failed:{failure.get('code')}"
    return {
        "outreach_complete": True,
        "outreach_summary": summary,
        "outreach_draft_ids": list(result.get("saved_draft_ids") or []),
        "outreach_failure": failure or {},
        "outreach_approval_artifact": dict(result.get("primary_approval_artifact") or {}),
        "outreach_approval_version": int(result.get("primary_approval_version") or 1),
        "side_effect_tokens": _append_side_effect(state, token),
    }


def build_research_graph(
    *, checkpointer: BaseCheckpointSaver[str] | None
) -> CompiledStateGraph[ResearchRunState, ResearchRunContext, ResearchRunState, ResearchRunState]:
    async def research_node(
        state: ResearchRunState,
        runtime: Runtime[ResearchRunContext],
        config: RunnableConfig,
    ) -> ResearchRunState:
        return await _research_subgraph(state, runtime, config, checkpointer=checkpointer)

    async def fit_node(
        state: ResearchRunState,
        runtime: Runtime[ResearchRunContext],
        config: RunnableConfig,
    ) -> ResearchRunState:
        return await _fit_subgraph(state, runtime, config, checkpointer=checkpointer)

    async def outreach_node(
        state: ResearchRunState,
        runtime: Runtime[ResearchRunContext],
        config: RunnableConfig,
    ) -> ResearchRunState:
        return await _outreach_subgraph(state, runtime, config, checkpointer=checkpointer)

    builder = StateGraph(ResearchRunState, context_schema=ResearchRunContext)
    add_policy_node(
        builder,
        agent_name=_PIPELINE_AGENT,
        node_name="supervisor",
        fn=_supervisor_node,
        timeout=30.0,
    )
    add_policy_node(builder, agent_name=_PIPELINE_AGENT, node_name="research", fn=research_node)
    add_policy_node(builder, agent_name=_PIPELINE_AGENT, node_name="fit", fn=fit_node)
    add_policy_node(builder, agent_name=_PIPELINE_AGENT, node_name="outreach", fn=outreach_node)
    add_policy_node(
        builder,
        agent_name=_PIPELINE_AGENT,
        node_name="human_approval",
        fn=human_approval,
        timeout=30.0,
    )

    builder.add_edge(START, "supervisor")
    builder.add_conditional_edges(
        "supervisor",
        _route_supervisor,
        {
            "research": "research",
            "fit": "fit",
            "outreach": "outreach",
            "human_approval": "human_approval",
            "__end__": END,
        },
    )
    builder.add_edge("research", "supervisor")
    builder.add_edge("fit", "supervisor")
    builder.add_edge("outreach", "supervisor")
    builder.add_edge("human_approval", "supervisor")
    return builder.compile(checkpointer=checkpointer)
