"""Compile intake / research subgraph."""

from __future__ import annotations

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.intake_research import nodes
from multiagent_os.agents.intake_research.state import IntakeResearchState
from multiagent_os.agents.policies import add_policy_node

_AGENT = "intake_research"


def build_intake_research_graph(
    *,
    checkpointer: BaseCheckpointSaver[str] | None = None,
) -> CompiledStateGraph[
    IntakeResearchState, ResearchRunContext, IntakeResearchState, IntakeResearchState
]:
    builder = StateGraph(IntakeResearchState, context_schema=ResearchRunContext)
    add_policy_node(builder, agent_name=_AGENT, node_name="validate_input", fn=nodes.validate_input)
    add_policy_node(builder, agent_name=_AGENT, node_name="parse_jd", fn=nodes.parse_jd)
    add_policy_node(builder, agent_name=_AGENT, node_name="plan_research", fn=nodes.plan_research)
    add_policy_node(builder, agent_name=_AGENT, node_name="research_loop", fn=nodes.research_loop)
    add_policy_node(builder, agent_name=_AGENT, node_name="synthesize", fn=nodes.synthesize)
    add_policy_node(
        builder, agent_name=_AGENT, node_name="validate_output", fn=nodes.validate_output
    )
    add_policy_node(builder, agent_name=_AGENT, node_name="repair_output", fn=nodes.repair_output)

    builder.add_edge(START, "validate_input")
    builder.add_edge("validate_input", "parse_jd")
    builder.add_edge("parse_jd", "plan_research")
    builder.add_edge("plan_research", "research_loop")
    builder.add_conditional_edges(
        "research_loop",
        nodes.route_after_research_loop,
        {"research_loop": "research_loop", "synthesize": "synthesize"},
    )
    builder.add_edge("synthesize", "validate_output")
    builder.add_conditional_edges(
        "validate_output",
        nodes.route_after_validate,
        {"repair_output": "repair_output", "__end__": END},
    )
    builder.add_edge("repair_output", "validate_output")
    return builder.compile(checkpointer=checkpointer)
