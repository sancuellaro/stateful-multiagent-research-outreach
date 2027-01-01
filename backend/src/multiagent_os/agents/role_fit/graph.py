"""Compile role-fit subgraph."""

from __future__ import annotations

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.policies import add_policy_node
from multiagent_os.agents.role_fit import nodes
from multiagent_os.agents.role_fit.state import RoleFitState

_AGENT = "role_fit"


def build_role_fit_graph(
    *,
    checkpointer: BaseCheckpointSaver[str] | None = None,
) -> CompiledStateGraph[RoleFitState, ResearchRunContext, RoleFitState, RoleFitState]:
    builder = StateGraph(RoleFitState, context_schema=ResearchRunContext)
    add_policy_node(builder, agent_name=_AGENT, node_name="validate_input", fn=nodes.validate_input)
    add_policy_node(builder, agent_name=_AGENT, node_name="retrieval_wave", fn=nodes.retrieval_wave)
    add_policy_node(builder, agent_name=_AGENT, node_name="retrieve_one", fn=nodes.retrieve_one)
    add_policy_node(builder, agent_name=_AGENT, node_name="assess", fn=nodes.assess)
    add_policy_node(builder, agent_name=_AGENT, node_name="critic", fn=nodes.critic)
    add_policy_node(builder, agent_name=_AGENT, node_name="revise_assess", fn=nodes.revise_assess)
    add_policy_node(builder, agent_name=_AGENT, node_name="score", fn=nodes.score)
    add_policy_node(builder, agent_name=_AGENT, node_name="strategy", fn=nodes.strategy)

    builder.add_edge(START, "validate_input")
    builder.add_edge("validate_input", "retrieval_wave")
    builder.add_conditional_edges(
        "retrieval_wave",
        nodes.route_retrieval,
        {"assess": "assess", "retrieve_one": "retrieve_one"},
    )
    builder.add_edge("retrieve_one", "retrieval_wave")
    builder.add_edge("assess", "critic")
    builder.add_conditional_edges(
        "critic",
        nodes.route_after_critic,
        {"revise_assess": "revise_assess", "score": "score"},
    )
    builder.add_edge("revise_assess", "critic")
    builder.add_edge("score", "strategy")
    builder.add_edge("strategy", END)
    return builder.compile(checkpointer=checkpointer)
