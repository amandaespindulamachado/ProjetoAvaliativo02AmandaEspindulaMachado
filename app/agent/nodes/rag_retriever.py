"""RAG Retriever node — fetches relevant docs from FAISS knowledge base."""
from __future__ import annotations

import time
from datetime import datetime, timezone

from app.agent.state import AgentState, AuditEntry
from app.observability.audit_logger import get_audit_logger


def rag_retriever_node(state: AgentState) -> AgentState:
    """Retrieve top-k relevant documents from the knowledge base."""
    logger = get_audit_logger()
    start = time.time()
    node_name = "rag_retriever"
    ticket_id = state.get("ticket_id", "unknown")
    trace_id = state.get("trace_id", "unknown")

    # Build query from intent + original message
    intent = state.get("intent", "") or ""
    message = state.get("original_message", "") or ""
    query = f"{intent} {message}".strip()

    rag_context: list[dict] = []
    outcome = "success"
    error_msg = None

    try:
        # Vector store is injected via app.state or passed as context
        from app.rag.knowledge_base import retrieve

        # Try to get vector store from a module-level singleton
        vector_store = _get_vector_store()
        if vector_store is not None and query:
            rag_context = retrieve(vector_store, query)
        else:
            rag_context = []

    except Exception as exc:
        outcome = "fallback"
        error_msg = str(exc)
        rag_context = []

    duration_ms = (time.time() - start) * 1000

    logger.log(
        event_type="node_end",
        node_name=node_name,
        ticket_id=ticket_id,
        trace_id=trace_id,
        outcome=outcome,
        duration_ms=round(duration_ms, 2),
        docs_retrieved=len(rag_context),
        fallback=error_msg is not None,
    )

    audit_entry: AuditEntry = {
        "node_name": node_name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": "node_end",
        "duration_ms": round(duration_ms, 2),
        "outcome": outcome,
        "details": {"docs_retrieved": len(rag_context), "query_length": len(query)},
    }

    return {
        **state,
        "rag_context": rag_context,
        "audit_trail": state.get("audit_trail", []) + [audit_entry],
    }


# ── Vector store singleton ────────────────────────────────────────────────────
_vector_store_instance = None


def set_vector_store(vs) -> None:
    global _vector_store_instance
    _vector_store_instance = vs


def _get_vector_store():
    return _vector_store_instance
