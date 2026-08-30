"""AgentState TypedDict and serialization utilities for LangGraph."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional

from typing_extensions import TypedDict


class AuditEntry(TypedDict):
    """Audit log entry per node execution."""

    node_name: str
    timestamp: str  # ISO 8601
    event_type: str  # node_start | node_end | error | security_event
    duration_ms: Optional[float]
    outcome: str  # success | failed | blocked | pending
    details: Optional[dict[str, Any]]


class SecurityFlag(TypedDict):
    """Security violation detected by Security_Guard node."""

    flag_type: str  # prompt_injection | role_bypass | rate_limit
    pattern_matched: str
    severity: str  # LOW | MEDIUM | HIGH | CRITICAL
    detected_at: str  # ISO 8601


class AgentState(TypedDict):
    """Shared state TypedDict for the LangGraph agent."""

    # Identification
    ticket_id: str
    customer_id: Optional[str]
    trace_id: Optional[str]

    # Classification
    category: Optional[str]  # cancelamento|rastreamento|reembolso|duvida_produto
    intent: Optional[str]
    original_message: Optional[str]

    # Order
    order_id: Optional[str]
    order_data: Optional[dict[str, Any]]

    # RAG
    rag_context: Optional[list[dict[str, Any]]]  # [{doc_id, content, score}]

    # Response
    response: Optional[str]

    # Approval
    requires_approval: bool
    approval_status: Optional[str]  # pending|approved|rejected|expired
    approval_requested_at: Optional[str]
    approved_by: Optional[str]

    # Security
    security_flags: list[SecurityFlag]  # empty list = no violations

    # Audit
    audit_trail: list[AuditEntry]  # one record per executed node

    # Session history
    session_history: Optional[list[dict[str, Any]]]

    # Control
    iteration_count: int
    error_info: Optional[dict[str, Any]]  # {code, message, node, timestamp}


def serialize_state(state: AgentState) -> str:
    """Serialize AgentState to a JSON string.

    Converts non-JSON-native types (datetime) to ISO 8601 strings.
    Returns a valid RFC 8259 JSON string.
    """

    def _default(obj: Any) -> Any:
        if isinstance(obj, datetime):
            return obj.isoformat() + "Z"
        raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

    return json.dumps(dict(state), default=_default, ensure_ascii=False)


def deserialize_state(data: str | dict) -> AgentState:
    """Deserialize a JSON string or dict back to AgentState.

    Raises ValueError with field name and expected type if validation fails.
    """
    if isinstance(data, str):
        try:
            raw = json.loads(data)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON payload: {exc}") from exc
    else:
        raw = data

    required_fields = {
        "ticket_id": str,
        "requires_approval": bool,
        "security_flags": list,
        "audit_trail": list,
        "iteration_count": int,
    }

    for field, expected_type in required_fields.items():
        value = raw.get(field)
        if value is None:
            raise ValueError(f"Campo obrigatório ausente ou nulo: '{field}' (esperado: {expected_type.__name__})")
        if not isinstance(value, expected_type):
            raise ValueError(
                f"Campo '{field}' tem tipo incorreto: recebido {type(value).__name__}, esperado {expected_type.__name__}"
            )

    # Build a clean AgentState dict with all optional fields defaulted
    state: AgentState = {
        "ticket_id": raw["ticket_id"],
        "customer_id": raw.get("customer_id"),
        "trace_id": raw.get("trace_id"),
        "category": raw.get("category"),
        "intent": raw.get("intent"),
        "original_message": raw.get("original_message"),
        "order_id": raw.get("order_id"),
        "order_data": raw.get("order_data"),
        "rag_context": raw.get("rag_context"),
        "response": raw.get("response"),
        "requires_approval": bool(raw["requires_approval"]),
        "approval_status": raw.get("approval_status"),
        "approval_requested_at": raw.get("approval_requested_at"),
        "approved_by": raw.get("approved_by"),
        "security_flags": raw["security_flags"],
        "audit_trail": raw["audit_trail"],
        "session_history": raw.get("session_history"),
        "iteration_count": int(raw["iteration_count"]),
        "error_info": raw.get("error_info"),
    }
    return state


def pretty_print_state(state: AgentState) -> str:
    """Format AgentState for display — one field per line as 'key: value'.

    Does NOT modify any field values; returns a formatted string.
    """
    lines: list[str] = []
    for key, value in state.items():
        lines.append(f"{key}: {value}")
    return "\n".join(lines)
