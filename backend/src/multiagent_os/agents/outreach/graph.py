"""Compile outreach subgraph."""

from __future__ import annotations

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.outreach import nodes
from multiagent_os.agents.outreach.state import OutreachState
from multiagent_os.agents.policies import add_policy_node

_AGENT = "outreach"


def build_outreach_graph(
    *,
    checkpointer: BaseCheckpointSaver[str] | None = None,
) -> CompiledStateGraph[OutreachState, ResearchRunContext, OutreachState, OutreachState]:
    builder = StateGraph(OutreachState, context_schema=ResearchRunContext)
    add_policy_node(builder, agent_name=_AGENT, node_name="validate_input", fn=nodes.validate_input)
    add_policy_node(builder, agent_name=_AGENT, node_name="choose_angle", fn=nodes.choose_angle)
    add_policy_node(builder, agent_name=_AGENT, node_name="draft", fn=nodes.draft)
    add_policy_node(builder, agent_name=_AGENT, node_name="critique", fn=nodes.critique)
    add_policy_node(builder, agent_name=_AGENT, node_name="revise", fn=nodes.revise)
    add_policy_node(builder, agent_name=_AGENT, node_name="ground_check", fn=nodes.ground_check)
    add_policy_node(builder, agent_name=_AGENT, node_name="fail_lint", fn=nodes.fail_lint)
    add_policy_node(builder, agent_name=_AGENT, node_name="save_draft", fn=nodes.save_draft)

    builder.add_edge(START, "validate_input")
    builder.add_conditional_edges(
        "validate_input",
        _route_after_validate,
        {"choose_angle": "choose_angle", "__end__": END},
    )
    builder.add_edge("choose_angle", "draft")
    builder.add_edge("draft", "critique")
    builder.add_conditional_edges(
        "critique",
        nodes.route_after_critique,
        {"revise": "revise", "ground_check": "ground_check"},
    )
    builder.add_edge("revise", "ground_check")
    builder.add_conditional_edges(
        "ground_check",
        nodes.route_after_ground,
        {"save_draft": "save_draft", "revise": "revise", "__fail__": "fail_lint"},
    )
    builder.add_edge("fail_lint", END)
    builder.add_conditional_edges(
        "save_draft",
        nodes.route_after_save,
        {"choose_angle": "choose_angle", "__end__": END},
    )
    return builder.compile(checkpointer=checkpointer)


def _route_after_validate(state: OutreachState) -> str:
    if state.get("failure"):
        return "__end__"
    return "choose_angle"
