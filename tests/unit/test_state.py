"""Unit tests for AgentState serialization and utilities."""
from __future__ import annotations

import json
import pytest

from app.agent.state import (
    AgentState,
    deserialize_state,
    pretty_print_state,
    serialize_state,
)


def _make_state(**overrides) -> AgentState:
    base: AgentState = {
        "ticket_id": "TKT-001",
        "customer_id": "CUST-001",
        "trace_id": "trace-abc",
        "category": "cancelamento",
        "intent": "cancelar pedido",
        "original_message": "Quero cancelar meu pedido",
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
    base.update(overrides)
    return base


class TestSerializeDeserialize:
    def test_round_trip_basic(self):
        state = _make_state()
        serialized = serialize_state(state)
        assert isinstance(serialized, str)
        restored = deserialize_state(serialized)
        assert restored["ticket_id"] == state["ticket_id"]
        assert restored["requires_approval"] == state["requires_approval"]
        assert restored["security_flags"] == state["security_flags"]
        assert restored["iteration_count"] == state["iteration_count"]

    def test_round_trip_with_nested_data(self):
        state = _make_state(
            order_data={"order_id": "ORD-A1B2C3D4", "status": "confirmado"},
            rag_context=[{"doc_id": "doc_001", "content": "texto", "score": 0.9}],
            audit_trail=[{"node_name": "classifier", "timestamp": "2025-08-28T10:00:00Z",
                          "event_type": "node_end", "duration_ms": 300.0,
                          "outcome": "success", "details": None}],
        )
        serialized = serialize_state(state)
        restored = deserialize_state(serialized)
        assert restored["order_data"]["status"] == "confirmado"
        assert len(restored["rag_context"]) == 1
        assert len(restored["audit_trail"]) == 1

    def test_round_trip_idempotent(self):
        state = _make_state(category="reembolso")
        s1 = serialize_state(state)
        s2 = serialize_state(deserialize_state(s1))
        assert json.loads(s1) == json.loads(s2)

    def test_deserialize_dict_input(self):
        state = _make_state()
        data = dict(state)
        restored = deserialize_state(data)
        assert restored["ticket_id"] == "TKT-001"

    def test_invalid_json_raises_value_error(self):
        with pytest.raises(ValueError, match="Invalid JSON"):
            deserialize_state("not-json")

    def test_missing_required_field_raises(self):
        data = dict(_make_state())
        del data["ticket_id"]
        with pytest.raises(ValueError, match="ticket_id"):
            deserialize_state(data)

    def test_null_required_field_raises(self):
        data = dict(_make_state())
        data["ticket_id"] = None
        with pytest.raises(ValueError, match="ticket_id"):
            deserialize_state(data)

    def test_wrong_type_raises(self):
        data = dict(_make_state())
        data["iteration_count"] = "not-an-int"
        with pytest.raises(ValueError, match="iteration_count"):
            deserialize_state(data)


class TestPrettyPrint:
    def test_returns_string(self):
        state = _make_state()
        result = pretty_print_state(state)
        assert isinstance(result, str)

    def test_each_field_on_own_line(self):
        state = _make_state()
        lines = pretty_print_state(state).split("\n")
        assert any("ticket_id: TKT-001" in line for line in lines)
        assert any("requires_approval: False" in line for line in lines)

    def test_does_not_modify_state(self):
        state = _make_state()
        original_id = state["ticket_id"]
        pretty_print_state(state)
        assert state["ticket_id"] == original_id
