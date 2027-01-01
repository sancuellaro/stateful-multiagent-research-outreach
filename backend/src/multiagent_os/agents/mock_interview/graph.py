"""Compile mock interview LangGraph (interrupt per answer)."""

from __future__ import annotations

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.mock_interview import nodes
from multiagent_os.agents.mock_interview.state import MockInterviewState
from multiagent_os.agents.policies import add_policy_node

_AGENT = "mock_interview"


def build_mock_interview_graph(
    *,
    checkpointer: BaseCheckpointSaver[str] | None = None,
) -> CompiledStateGraph[
    MockInterviewState, ResearchRunContext, MockInterviewState, MockInterviewState
]:
    builder = StateGraph(MockInterviewState, context_schema=ResearchRunContext)
    add_policy_node(builder, agent_name=_AGENT, node_name="init_session", fn=nodes.init_session)
    add_policy_node(builder, agent_name=_AGENT, node_name="ask_question", fn=nodes.ask_question)
    add_policy_node(
        builder,
        agent_name=_AGENT,
        node_name="evaluate_answer",
        fn=nodes.evaluate_answer,
    )
    add_policy_node(builder, agent_name=_AGENT, node_name="ask_follow_up", fn=nodes.ask_follow_up)
    add_policy_node(builder, agent_name=_AGENT, node_name="advance_turn", fn=nodes.advance_turn)
    add_policy_node(
        builder,
        agent_name=_AGENT,
        node_name="finalize_report",
        fn=nodes.finalize_report,
    )

    builder.add_edge(START, "init_session")
    builder.add_conditional_edges(
        "init_session",
        nodes.route_after_init,
        {"ask_question": "ask_question", "finalize": "finalize_report"},
    )
    builder.add_edge("ask_question", "evaluate_answer")
    builder.add_conditional_edges(
        "evaluate_answer",
        nodes.route_after_evaluate,
        {"ask_follow_up": "ask_follow_up", "advance_turn": "advance_turn"},
    )
    builder.add_edge("ask_follow_up", "evaluate_answer")
    builder.add_conditional_edges(
        "advance_turn",
        nodes.route_after_advance,
        {"ask_question": "ask_question", "finalize": "finalize_report"},
    )
    builder.add_edge("finalize_report", END)
    return builder.compile(checkpointer=checkpointer)
