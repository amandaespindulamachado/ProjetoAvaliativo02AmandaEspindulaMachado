"""Integration test — RAG fallback when no documents retrieved."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app.agent.state import AgentState


def _make_state() -> AgentState:
    return {
        "ticket_id": "TKT-RAG-001",
        "customer_id": "CUST-001",
        "trace_id": "trace-rag",
        "category": "duvida_produto",
        "intent": "verificar garantia",
        "original_message": "O produto tem garantia de 1 ano?",
        "order_id": None,
        "order_data": None,
        "rag_context": None,
        "response": None,
        "requires_approval": False,
        "approval_status": None,
        "approval_requested_at": None,
        "approved_by": None,
        "security_flags": [],
        "audit_trail": [],
        "session_history": None,
        "iteration_count": 0,
        "error_info": None,
    }


class TestRagFallback:
    def test_no_vector_store_returns_empty_context(self):
        """When no vector store is set, rag_context should be empty list."""
        from app.agent.nodes.rag_retriever import rag_retriever_node, set_vector_store

        set_vector_store(None)
        state = _make_state()
        result = rag_retriever_node(state)

        assert result["rag_context"] == []
        assert len(result["audit_trail"]) == 1

    def test_empty_results_returns_empty_context(self):
        """When store returns no results, rag_context must be []."""
        from app.agent.nodes.rag_retriever import rag_retriever_node, set_vector_store

        mock_store = MagicMock()
        mock_store.similarity_search_with_score.return_value = []
        set_vector_store(mock_store)

        state = _make_state()
        result = rag_retriever_node(state)

        assert result["rag_context"] == []
        set_vector_store(None)

    def test_flow_continues_with_empty_rag(self):
        """Even with empty rag_context, response_generator should still produce a response."""
        import json
        from unittest.mock import MagicMock, patch
        from app.agent.nodes.response_generator import response_generator_node

        mock_resp = MagicMock()
        mock_resp.content = json.dumps({
            "response": "Não encontrei informações específicas, mas posso ajudar.",
            "requires_approval": False,
            "action_requested": "none",
            "action_params": {},
        })
        mock_resp.usage_metadata = None

        with patch("app.agent.nodes.response_generator.ChatOpenAI") as mock_cls:
            mock_llm = MagicMock()
            mock_llm.invoke.return_value = mock_resp
            mock_cls.return_value = mock_llm

            state = {**_make_state(), "rag_context": [], "order_data": None}
            result = response_generator_node(state)

        assert result["response"]
        assert len(result["response"]) > 0

    def test_store_exception_returns_empty_context(self):
        """If vector store raises, rag_context must still be set to []."""
        from app.agent.nodes.rag_retriever import rag_retriever_node, set_vector_store

        mock_store = MagicMock()
        mock_store.similarity_search_with_score.side_effect = RuntimeError("FAISS error")
        set_vector_store(mock_store)

        state = _make_state()
        result = rag_retriever_node(state)

        assert result["rag_context"] == []
        set_vector_store(None)

    def test_audit_outcome_is_fallback_on_exception(self):
        from app.agent.nodes.rag_retriever import rag_retriever_node, set_vector_store

        mock_store = MagicMock()
        mock_store.similarity_search_with_score.side_effect = RuntimeError("error")
        set_vector_store(mock_store)

        state = _make_state()
        result = rag_retriever_node(state)

        outcomes = [e["outcome"] for e in result["audit_trail"]]
        assert "fallback" in outcomes
        set_vector_store(None)
