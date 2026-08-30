"""Integration test — full cancellation flow with LLM mock."""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from app.agent.state import AgentState


def _make_initial_state(ticket_id: str = "TKT-INT-001") -> AgentState:
    return {
        "ticket_id": ticket_id,
        "customer_id": "CUST-001",
        "trace_id": "trace-int-001",
        "category": None,
        "intent": None,
        "original_message": "Quero cancelar meu pedido ORD-A1B2C3D4",
        "order_id": "ORD-A1B2C3D4",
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


class TestSecurityGuardPassthrough:
    """Security guard should pass clean messages."""

    def test_clean_message_no_flags(self):
        from app.agent.nodes.security_guard import security_guard_node

        state = _make_initial_state()
        result = security_guard_node(state)

        assert result["security_flags"] == []
        assert len(result["audit_trail"]) == 1
        assert result["audit_trail"][0]["node_name"] == "security_guard"
        assert result["audit_trail"][0]["outcome"] == "success"


class TestClassifierNode:
    """Classifier should extract category and intent from message."""

    def test_classifier_with_mock_llm(self):
        from app.agent.nodes.classifier import classifier_node

        mock_response = MagicMock()
        mock_response.content = json.dumps({
            "category": "cancelamento",
            "intent": "cancelar pedido ORD-A1B2C3D4",
            "order_id": "ORD-A1B2C3D4",
            "confidence": 0.98,
        })
        mock_response.usage_metadata = {"input_tokens": 200, "output_tokens": 50}

        with patch("app.agent.nodes.classifier.ChatOpenAI") as mock_llm_cls:
            mock_llm = MagicMock()
            mock_llm.invoke.return_value = mock_response
            mock_llm_cls.return_value = mock_llm

            state = _make_initial_state()
            result = classifier_node(state)

        assert result["category"] == "cancelamento"
        assert "cancelar" in result["intent"].lower()
        assert result["order_id"] == "ORD-A1B2C3D4"
        assert len(result["audit_trail"]) >= 1


class TestOrderFetcherNode:
    """Order fetcher should retrieve order data from backend."""

    def test_order_fetcher_existing_order(self):
        from app.agent.nodes.order_fetcher import order_fetcher_node

        state = {**_make_initial_state(), "order_id": "ORD-A1B2C3D4"}
        result = order_fetcher_node(state)

        assert result["order_data"] is not None
        assert result["order_data"].get("order_id") == "ORD-A1B2C3D4"
        assert len(result["audit_trail"]) >= 1

    def test_order_fetcher_missing_order_id(self):
        from app.agent.nodes.order_fetcher import order_fetcher_node

        state = {**_make_initial_state(), "order_id": None}
        result = order_fetcher_node(state)

        assert result["order_data"] is None
        assert result["audit_trail"][-1]["outcome"] == "skipped"


class TestRagRetrieverNode:
    """RAG retriever should populate rag_context."""

    def test_rag_retriever_with_mock_store(self):
        from langchain.schema import Document
        from app.agent.nodes.rag_retriever import rag_retriever_node, set_vector_store

        mock_store = MagicMock()
        mock_store.similarity_search_with_score.return_value = [
            (Document(page_content="Você pode cancelar em 7 dias.",
                      metadata={"doc_id": "faq_cancel_001", "title": "Cancelamento"}), 0.15),
        ]
        set_vector_store(mock_store)

        state = {**_make_initial_state(), "intent": "cancelar pedido"}
        result = rag_retriever_node(state)

        assert result["rag_context"] is not None
        assert len(result["rag_context"]) >= 1
        assert result["rag_context"][0]["doc_id"] == "faq_cancel_001"

        # Cleanup
        set_vector_store(None)

    def test_rag_retriever_no_store_returns_empty(self):
        from app.agent.nodes.rag_retriever import rag_retriever_node, set_vector_store

        set_vector_store(None)
        state = {**_make_initial_state(), "intent": "cancelar pedido"}
        result = rag_retriever_node(state)

        assert result["rag_context"] == []


class TestResponseGeneratorNode:
    """Response generator should set requires_approval=True for cancellations."""

    def test_cancellation_sets_requires_approval(self):
        from app.agent.nodes.response_generator import response_generator_node

        mock_response = MagicMock()
        mock_response.content = json.dumps({
            "response": "Sua solicitação de cancelamento está sendo processada.",
            "requires_approval": True,
            "action_requested": "cancel_order",
            "action_params": {"order_id": "ORD-A1B2C3D4", "reason": "Desistência"},
        })
        mock_response.usage_metadata = None

        with patch("app.agent.nodes.response_generator.ChatOpenAI") as mock_llm_cls:
            mock_llm = MagicMock()
            mock_llm.invoke.return_value = mock_response
            mock_llm_cls.return_value = mock_llm

            state = {
                **_make_initial_state(),
                "category": "cancelamento",
                "intent": "cancelar pedido ORD-A1B2C3D4",
                "order_data": {"order_id": "ORD-A1B2C3D4", "status": "confirmado", "total_amount": 359.90},
                "rag_context": [],
            }
            result = response_generator_node(state)

        assert result["requires_approval"] is True
        assert result["response"] is not None
        assert len(result["audit_trail"]) >= 1


class TestAuditTrailCompleteness:
    """After running security_guard + classifier + order_fetcher, audit trail must have entries."""

    def test_audit_trail_has_entry_per_node(self):
        from app.agent.nodes.security_guard import security_guard_node
        from app.agent.nodes.order_fetcher import order_fetcher_node

        state = _make_initial_state()
        state = security_guard_node(state)
        state = order_fetcher_node(state)

        nodes_logged = [e["node_name"] for e in state["audit_trail"]]
        assert "security_guard" in nodes_logged
        assert "order_fetcher" in nodes_logged

    def test_final_response_not_empty(self):
        from app.agent.nodes.response_generator import response_generator_node

        mock_response = MagicMock()
        mock_response.content = json.dumps({
            "response": "Resposta de teste",
            "requires_approval": False,
            "action_requested": "none",
            "action_params": {},
        })
        mock_response.usage_metadata = None

        with patch("app.agent.nodes.response_generator.ChatOpenAI") as mock_cls:
            mock_llm = MagicMock()
            mock_llm.invoke.return_value = mock_response
            mock_cls.return_value = mock_llm

            state = {**_make_initial_state(), "category": "duvida_produto",
                     "intent": "dúvida geral", "order_data": None, "rag_context": []}
            result = response_generator_node(state)

        assert result["response"]
        assert len(result["response"]) > 0
