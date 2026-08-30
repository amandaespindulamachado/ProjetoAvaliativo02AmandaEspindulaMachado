"""LangGraph agent graph construction and compilation."""
from __future__ import annotations

from langgraph.graph import END, StateGraph

from app.agent.edges import (
    route_after_approval,
    route_after_response,
    route_after_security,
)
from app.agent.nodes import (
    action_executor_node,
    classifier_node,
    human_approval_gate_node,
    order_fetcher_node,
    rag_retriever_node,
    response_generator_node,
    security_guard_node,
)
from app.agent.state import AgentState


def build_graph(checkpointer=None):
    """Build and compile the LangGraph StateGraph.

    Args:
        checkpointer: SqliteSaver instance for session persistence.
                      When provided, the graph is compiled with interrupt support.

    Returns:
        Compiled LangGraph CompiledStateGraph.
    """
    graph = StateGraph(AgentState)

    # ── Register nodes ────────────────────────────────────────────────────────
    graph.add_node("security_guard", security_guard_node)
    graph.add_node("classifier", classifier_node)
    graph.add_node("rag_retriever", rag_retriever_node)
    graph.add_node("order_fetcher", order_fetcher_node)
    graph.add_node("response_generator", response_generator_node)
    graph.add_node("human_approval_gate", human_approval_gate_node)
    graph.add_node("action_executor", action_executor_node)

    # ── Entry point ───────────────────────────────────────────────────────────
    graph.set_entry_point("security_guard")

    # ── Edge: security_guard → classifier | END ───────────────────────────────
    graph.add_conditional_edges(
        "security_guard",
        route_after_security,
        {"continue": "classifier", "end": END},
    )

    # ── Fan-out: classifier → rag_retriever + order_fetcher (parallel) ────────
    graph.add_edge("classifier", "rag_retriever")
    graph.add_edge("classifier", "order_fetcher")

    # ── Fan-in: both → response_generator ────────────────────────────────────
    graph.add_edge("rag_retriever", "response_generator")
    graph.add_edge("order_fetcher", "response_generator")

    # ── Edge: response_generator → approval_gate | action_executor | END ─────
    graph.add_conditional_edges(
        "response_generator",
        route_after_response,
        {
            "approval": "human_approval_gate",
            "execute": "action_executor",
            "end": END,
        },
    )

    # ── Edge: human_approval_gate → action_executor | response_generator ─────
    graph.add_conditional_edges(
        "human_approval_gate",
        route_after_approval,
        {
            "approved": "action_executor",
            "rejected": "response_generator",
            "expired": "response_generator",
            "pending": "human_approval_gate",
        },
    )

    # ── action_executor → END ─────────────────────────────────────────────────
    graph.add_edge("action_executor", END)

    # ── Compile ───────────────────────────────────────────────────────────────
    compile_kwargs: dict = {}
    if checkpointer is not None:
        compile_kwargs["checkpointer"] = checkpointer
        compile_kwargs["interrupt_before"] = ["human_approval_gate"]

    return graph.compile(**compile_kwargs)
