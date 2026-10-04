
from __future__ import annotations

from langgraph.graph import END, StateGraph

from src.agent.nodes import create_nodes, should_continue
from src.agent.state import AgentState
from src.browser.engine import BrowserEngine
from src.llm.client import LLMClient


def build_graph(llm: LLMClient, engine: BrowserEngine) -> StateGraph:
    """Construct the LangGraph agent loop.

    Graph: START → initialize → observe → reason → act → [routing]
        routing: observe | reason | respond → END
    """
    nodes = create_nodes(llm, engine)

    graph = StateGraph(AgentState)

    graph.add_node("initialize", nodes["initialize"])
    graph.add_node("observe", nodes["observe"])
    graph.add_node("reason", nodes["reason"])
    graph.add_node("act", nodes["act"])
    graph.add_node("respond", nodes["respond"])

    graph.set_entry_point("initialize")
    graph.add_edge("initialize", "observe")
    graph.add_edge("observe", "reason")
    graph.add_edge("reason", "act")

    graph.add_conditional_edges(
        "act",
        should_continue,
        {
            "observe": "observe",
            "reason": "reason",
            "respond": "respond",
        },
    )

    graph.add_edge("respond", END)

    return graph.compile()
