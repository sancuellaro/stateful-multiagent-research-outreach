"""Compile CV tailoring subgraph."""

from __future__ import annotations

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.cv_tailoring import nodes
from multiagent_os.agents.cv_tailoring.state import CvTailoringState
from multiagent_os.agents.policies import add_policy_node

_AGENT = "cv_tailoring"


def build_cv_tailoring_graph(
    *, checkpointer: BaseCheckpointSaver[str] | None = None
) -> CompiledStateGraph[CvTailoringState, ResearchRunContext, CvTailoringState, CvTailoringState]:
    builder = StateGraph(CvTailoringState, context_schema=ResearchRunContext)
    add_policy_node(
        builder,
        agent_name=_AGENT,
        node_name="analyze_target",
        fn=nodes.analyze_target_node,
    )
    add_policy_node(
        builder,
        agent_name=_AGENT,
        node_name="select_evidence",
        fn=nodes.select_evidence_node,
    )
    add_policy_node(builder, agent_name=_AGENT, node_name="order", fn=nodes.order_node)
    add_policy_node(builder, agent_name=_AGENT, node_name="rephrase", fn=nodes.rephrase_node)
    add_policy_node(builder, agent_name=_AGENT, node_name="assemble", fn=nodes.assemble_node)
    add_policy_node(builder, agent_name=_AGENT, node_name="verifier", fn=nodes.verifier_node)
    add_policy_node(builder, agent_name=_AGENT, node_name="remediate", fn=nodes.remediate_node)
    add_policy_node(
        builder,
        agent_name=_AGENT,
        node_name="human_approval",
        fn=nodes.human_approval_node,
        timeout=30.0,
    )

    builder.add_edge(START, "analyze_target")
    builder.add_edge("analyze_target", "select_evidence")
    builder.add_edge("select_evidence", "order")
    builder.add_edge("order", "rephrase")
    builder.add_conditional_edges(
        "rephrase",
        nodes.route_after_rephrase,
        {"rephrase": "rephrase", "assemble": "assemble"},
    )
    builder.add_edge("assemble", "verifier")
    builder.add_conditional_edges(
        "verifier",
        nodes.route_after_verifier,
        {
            "human_approval": "human_approval",
            "rephrase": "rephrase",
            "remediate": "remediate",
        },
    )
    builder.add_edge("remediate", "verifier")
    builder.add_edge("human_approval", END)
    return builder.compile(checkpointer=checkpointer)
