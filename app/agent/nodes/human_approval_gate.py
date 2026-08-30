"""Human Approval Gate node — persists state and suspends graph for human decision."""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone

from app.agent.state import AgentState, AuditEntry
from app.observability.audit_logger import get_audit_logger


def human_approval_gate_node(state: AgentState) -> AgentState:
    """Record approval request timestamp and check for timeout.

    The graph is compiled with interrupt_before=["human_approval_gate"],
    so this node only runs AFTER the human has submitted a decision via the API.
    It validates the timeout and emits audit events.
    """
    logger = get_audit_logger()
    start = time.time()
    node_name = "human_approval_gate"
    ticket_id = state.get("ticket_id", "unknown")
    trace_id = state.get("trace_id", "unknown")

    approval_status = state.get("approval_status")
    approval_requested_at = state.get("approval_requested_at")
    timeout_seconds = int(os.getenv("APPROVAL_TIMEOUT_SECONDS", "300"))

    # Set requested_at on first entry
    if not approval_requested_at:
        approval_requested_at = datetime.now(timezone.utc).isoformat()
        logger.log(
            event_type="approval_requested",
            node_name=node_name,
            ticket_id=ticket_id,
            trace_id=trace_id,
            outcome="pending",
        )

    # Check timeout
    if approval_requested_at and approval_status == "pending":
        try:
            from datetime import datetime as dt
            requested_dt = dt.fromisoformat(approval_requested_at.replace("Z", "+00:00"))
            elapsed = (datetime.now(timezone.utc) - requested_dt).total_seconds()
            if elapsed > timeout_seconds:
                approval_status = "expired"
                logger.log(
                    event_type="approval_received",
                    node_name=node_name,
                    ticket_id=ticket_id,
                    trace_id=trace_id,
                    outcome="expired",
                    elapsed_seconds=round(elapsed, 1),
                )
        except Exception:
            pass

    duration_ms = (time.time() - start) * 1000

    if approval_status in ("approved", "rejected"):
        logger.log(
            event_type="approval_received",
            node_name=node_name,
            ticket_id=ticket_id,
            trace_id=trace_id,
            outcome=approval_status,
            duration_ms=round(duration_ms, 2),
            approved_by=state.get("approved_by"),
        )

    audit_entry: AuditEntry = {
        "node_name": node_name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": "node_end",
        "duration_ms": round(duration_ms, 2),
        "outcome": approval_status or "pending",
        "details": {
            "approval_status": approval_status,
            "approved_by": state.get("approved_by"),
        },
    }

    return {
        **state,
        "approval_status": approval_status,
        "approval_requested_at": approval_requested_at,
        "audit_trail": state.get("audit_trail", []) + [audit_entry],
    }
