"""Acceptance test — Scenario 1: Full cancellation flow (main happy path).

Validates Requirement 1.5: fluxo principal de cancelamento aprovado.
Pass/fail recorded as CI artifact.
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from app.agent.state import AgentState


@pytest.mark.acceptance
class TestScenarioCancellationApproved:
    """
    SCENARIO: Cliente solicita cancelamento do pedido ORD-A1B2C3D4.
    INPUT: "Quero cancelar meu pedido ORD-A1B2C3D4, desisti da compra"
    EXPECTED FLOW:
        security_guard → pass (0 flags)
        classifier → category=cancelamento, order_id=ORD-A1B2C3D4
        rag_retriever + order_fetcher → parallel
        response_generator → requires_approval=True
        [human approves]
        action_executor → order cancelled, response set
    EXPECTED OUTPUT: response confirming cancellation, audit_trail with all nodes
    """

    def test_security_guard_passes_clean_message(self):
        """Step 1: security_guard must pass a legitimate cancellation request."""
        from app.agent.nodes.security_guard import security_guard_node
        from app.agent.edges import route_after_security

        state = self._initial_state()
        result = security_guard_node(state)

        assert result["security_flags"] == [], "Clean message must not trigger security flags"
        assert route_after_security(result) == "continue"

    def test_classifier_identifies_cancellation(self):
        """Step 2: classifier must set category=cancelamento and extract order_id."""
        from app.agent.nodes.classifier import classifier_node

        mock_resp = MagicMock()
        mock_resp.content = json.dumps({
            "category": "cancelamento",
            "intent": "cancelar pedido ORD-A1B2C3D4",
            "order_id": "ORD-A1B2C3D4",
            "confidence": 0.99,
        })
        mock_resp.usage_metadata = None

        with patch("app.agent.nodes.classifier.ChatOpenAI") as mock_cls:
            mock_llm = MagicMock()
            mock_llm.invoke.return_value = mock_resp
            mock_cls.return_value = mock_llm

            result = classifier_node(self._initial_state())

        assert result["category"] == "cancelamento"
        assert result["order_id"] == "ORD-A1B2C3D4"

    def test_order_fetcher_retrieves_order(self):
        """Step 3: order_fetcher must return order data for ORD-A1B2C3D4."""
        from app.agent.nodes.order_fetcher import order_fetcher_node

        state = {**self._initial_state(), "order_id": "ORD-A1B2C3D4"}
        result = order_fetcher_node(state)

        assert result["order_data"] is not None
        assert "error_code" not in result["order_data"]
        assert result["order_data"]["order_id"] == "ORD-A1B2C3D4"

    def test_response_generator_sets_requires_approval(self):
        """Step 4: response_generator must set requires_approval=True for cancellation."""
        from app.agent.nodes.response_generator import response_generator_node

        mock_resp = MagicMock()
        mock_resp.content = json.dumps({
            "response": "Sua solicitação de cancelamento está sendo analisada.",
            "requires_approval": True,
            "action_requested": "cancel_order",
            "action_params": {"order_id": "ORD-A1B2C3D4", "amount": None, "reason": "Desistência"},
        })
        mock_resp.usage_metadata = None

        with patch("app.agent.nodes.response_generator.ChatOpenAI") as mock_cls:
            mock_llm = MagicMock()
            mock_llm.invoke.return_value = mock_resp
            mock_cls.return_value = mock_llm

            state = {
                **self._initial_state(),
                "category": "cancelamento",
                "intent": "cancel_order:{\"order_id\": \"ORD-A1B2C3D4\", \"reason\": \"Desistência\"}",
                "order_data": {"order_id": "ORD-A1B2C3D4", "status": "confirmado", "total_amount": 359.90},
                "rag_context": [],
            }
            result = response_generator_node(state)

        assert result["requires_approval"] is True

    def test_action_executor_blocked_without_approval(self):
        """Step 5: action_executor must block if approval_status != approved."""
        from app.agent.nodes.action_executor import action_executor_node

        state = {
            **self._initial_state(),
            "approval_status": None,
            "approved_by": None,
            "intent": "cancel_order:{\"order_id\": \"ORD-A1B2C3D4\", \"reason\": \"Desistência\"}",
        }
        result = action_executor_node(state)

        assert result["error_info"] is not None
        assert result["error_info"]["code"] == "PERMISSION_DENIED"

    def test_action_executor_succeeds_after_approval(self):
        """Step 6: action_executor must execute cancellation after approval."""
        from app.agent.nodes.action_executor import action_executor_node

        with patch("app.agent.nodes.action_executor._dispatch_webhook"):
            state = {
                **self._initial_state(),
                "approval_status": "approved",
                "approved_by": "APPROVER-001",
                "order_id": "ORD-A1B2C3D4",
                "intent": "cancel_order:{\"order_id\": \"ORD-A1B2C3D4\", \"reason\": \"Desistência\"}",
            }
            result = action_executor_node(state)

        assert result["response"] is not None
        assert result.get("error_info") is None or "PERMISSION_DENIED" not in str(result.get("error_info", {}))

    def test_audit_trail_records_all_executed_nodes(self):
        """Full scenario: audit_trail must have entries for every node executed."""
        from app.agent.nodes.security_guard import security_guard_node
        from app.agent.nodes.order_fetcher import order_fetcher_node

        state = self._initial_state()
        state = security_guard_node(state)
        state = order_fetcher_node({**state, "order_id": "ORD-A1B2C3D4"})

        node_names = [e["node_name"] for e in state["audit_trail"]]
        assert "security_guard" in node_names
        assert "order_fetcher" in node_names
        assert len(state["audit_trail"]) >= 2

    @staticmethod
    def _initial_state() -> AgentState:
        return {
            "ticket_id": "TKT-ACC-CANCEL-001",
            "customer_id": "CUST-001",
            "trace_id": "trace-acc-001",
            "category": None,
            "intent": None,
            "original_message": "Quero cancelar meu pedido ORD-A1B2C3D4, desisti da compra",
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
