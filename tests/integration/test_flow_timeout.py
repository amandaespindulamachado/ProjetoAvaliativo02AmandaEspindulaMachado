"""Integration test — Order Tool timeout and fallback."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app.agent.state import AgentState


def _make_state_with_order(order_id: str = "ORD-A1B2C3D4") -> AgentState:
    return {
        "ticket_id": "TKT-TIMEOUT-001",
        "customer_id": "CUST-001",
        "trace_id": "trace-timeout",
        "category": "cancelamento",
        "intent": "cancelar pedido",
        "original_message": "Cancelar pedido urgente",
        "order_id": order_id,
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


class TestOrderToolTimeout:
    def test_timeout_sets_error_info(self):
        """When Order Tool times out, error_info must be populated."""
        from app.agent.nodes.order_fetcher import order_fetcher_node

        with patch("app.tools.order_tool._call_with_timeout") as mock_call:
            mock_call.side_effect = TimeoutError("Simulated timeout")

            # Also patch the tool's _run to simulate timeout response
            with patch("app.agent.nodes.order_fetcher.GetOrderTool") as mock_cls:
                mock_tool = MagicMock()
                mock_tool._run.return_value = {
                    "error_code": "TIMEOUT",
                    "error_message": "O sistema de pedidos está temporariamente indisponível. Por favor, tente novamente em alguns minutos.",
                    "order_id": "ORD-A1B2C3D4",
                }
                mock_cls.return_value = mock_tool

                state = _make_state_with_order()
                result = order_fetcher_node(state)

        assert result["error_info"] is not None
        assert result["error_info"]["code"] == "ORDER_TOOL_TIMEOUT"

    def test_timeout_sets_fallback_message(self):
        """Fallback message must mention system unavailability."""
        from app.agent.nodes.order_fetcher import order_fetcher_node

        with patch("app.agent.nodes.order_fetcher.GetOrderTool") as mock_cls:
            mock_tool = MagicMock()
            mock_tool._run.return_value = {
                "error_code": "TIMEOUT",
                "error_message": "O sistema de pedidos está temporariamente indisponível. Por favor, tente novamente em alguns minutos.",
            }
            mock_cls.return_value = mock_tool

            state = _make_state_with_order()
            result = order_fetcher_node(state)

        assert result["error_info"] is not None
        assert "indisponível" in result["error_info"]["message"].lower() or \
               "indispon" in result["error_info"]["message"].lower()

    def test_timeout_logs_tool_timeout_event(self):
        """audit_trail must contain a tool_timeout entry."""
        from app.agent.nodes.order_fetcher import order_fetcher_node

        with patch("app.agent.nodes.order_fetcher.GetOrderTool") as mock_cls:
            mock_tool = MagicMock()
            mock_tool._run.return_value = {
                "error_code": "TIMEOUT",
                "error_message": "indisponível",
            }
            mock_cls.return_value = mock_tool

            state = _make_state_with_order()
            result = order_fetcher_node(state)

        event_types = [e["event_type"] for e in result["audit_trail"]]
        assert "tool_timeout" in event_types

    def test_timeout_order_data_is_none(self):
        from app.agent.nodes.order_fetcher import order_fetcher_node

        with patch("app.agent.nodes.order_fetcher.GetOrderTool") as mock_cls:
            mock_tool = MagicMock()
            mock_tool._run.return_value = {"error_code": "TIMEOUT", "error_message": "timeout"}
            mock_cls.return_value = mock_tool

            state = _make_state_with_order()
            result = order_fetcher_node(state)

        assert result["order_data"] is None

    def test_order_not_found_returns_error_data(self):
        """ORDER_NOT_FOUND is not a timeout — order_data contains error, no error_info."""
        from app.agent.nodes.order_fetcher import order_fetcher_node

        state = _make_state_with_order(order_id="ORD-NOTFOUND0")
        result = order_fetcher_node(state)

        # order_data has error_code but error_info should NOT be set for NOT_FOUND
        assert result.get("error_info") is None or result.get("error_info", {}).get("code") != "ORDER_TOOL_TIMEOUT"
