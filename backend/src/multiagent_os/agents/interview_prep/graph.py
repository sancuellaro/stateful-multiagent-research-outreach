"""Compile interview prep subgraph."""

from __future__ import annotations

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.interview_prep import nodes
from multiagent_os.agents.interview_prep.state import InterviewPrepState
from multiagent_os.agents.policies import add_policy_node

_AGENT = "interview_prep"


def build_interview_prep_graph(
    *,
    checkpointer: BaseCheckpointSaver[str] | None = None,
) -> CompiledStateGraph[
    InterviewPrepState, ResearchRunContext, InterviewPrepState, InterviewPrepState
]:
    builder = StateGraph(InterviewPrepState, context_schema=ResearchRunContext)
    add_policy_node(builder, agent_name=_AGENT, node_name="gather", fn=nodes.gather)
    add_policy_node(
        builder,
        agent_name=_AGENT,
        node_name="plan_coverage",
        fn=nodes.plan_coverage,
    )
    add_policy_node(builder, agent_name=_AGENT, node_name="generate_wave", fn=nodes.generate_wave)
    add_policy_node(
        builder,
        agent_name=_AGENT,
        node_name="generate_category",
        fn=nodes.generate_category,
    )
    add_policy_node(builder, agent_name=_AGENT, node_name="dedupe", fn=nodes.dedupe)
    add_policy_node(
        builder,
        agent_name=_AGENT,
        node_name="quality_check",
        fn=nodes.quality_check,
    )

    builder.add_edge(START, "gather")
    builder.add_edge("gather", "plan_coverage")
    builder.add_edge("plan_coverage", "generate_wave")
    builder.add_conditional_edges(
        "generate_wave",
        nodes.route_generate,
        {"dedupe": "dedupe", "generate_category": "generate_category"},
    )
    builder.add_edge("generate_category", "generate_wave")
    builder.add_edge("dedupe", "quality_check")
    builder.add_edge("quality_check", END)
    return builder.compile(checkpointer=checkpointer)
