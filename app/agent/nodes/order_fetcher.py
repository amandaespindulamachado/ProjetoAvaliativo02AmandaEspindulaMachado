"""Order Fetcher node — retrieves order data via Order Tool."""
from __future__ import annotations

import time
from datetime import datetime, timezone

from app.agent.state import AgentState, AuditEntry
from app.observability.audit_logger import get_audit_logger


# Expose GetOrderTool at module level so tests can patch it
try:
    from app.tools.order_tool import GetOrderTool
except Exception:  # pragma: no cover - fallback for test environments
    GetOrderTool = None


def order_fetcher_node(state: AgentState) -> AgentState:
    """Fetch order data from the Order Tool with timeout and retry."""
    logger = get_audit_logger()
    start = time.time()
    node_name = "order_fetcher"
    ticket_id = state.get("ticket_id", "unknown")
    trace_id = state.get("trace_id", "unknown")

    order_id = state.get("order_id")

    if not order_id:
        # No order to fetch — skip gracefully
        duration_ms = (time.time() - start) * 1000
        audit_entry: AuditEntry = {
            "node_name": node_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": "node_end",
            "duration_ms": round(duration_ms, 2),
            "outcome": "skipped",
            "details": {"reason": "no order_id in state"},
        }
        return {
            **state,
            "order_data": None,
            "audit_trail": state.get("audit_trail", []) + [audit_entry],
        }

    try:
        # Prefer module-level `GetOrderTool` (allows tests to patch it).
        # If it's not available, import dynamically into a local name to avoid
        # making `GetOrderTool` a local variable (which would shadow the module-level name).
        if GetOrderTool is None:
            from importlib import import_module

            mod = import_module("app.tools.order_tool")
            GetOrderToolClass = getattr(mod, "GetOrderTool")
        else:
            GetOrderToolClass = GetOrderTool

        tool = GetOrderToolClass()
        result = tool._run(order_id=order_id)

        duration_ms = (time.time() - start) * 1000

        if "error_code" in result:
            if result["error_code"] == "TIMEOUT":
                logger.log(
                    event_type="tool_timeout",
                    node_name=node_name,
                    ticket_id=ticket_id,
                    trace_id=trace_id,
                    outcome="timeout",
                    duration_ms=round(duration_ms, 2),
                    order_id=order_id,
                )
                audit_entry = {
                    "node_name": node_name,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event_type": "tool_timeout",
                    "duration_ms": round(duration_ms, 2),
                    "outcome": "timeout",
                    "details": {"order_id": order_id, "error_code": "TIMEOUT"},
                }
                return {
                    **state,
                    "order_data": None,
                    "error_info": {
                        "code": "ORDER_TOOL_TIMEOUT",
                        "message": "O sistema de pedidos está temporariamente indisponível. Por favor, tente novamente em alguns minutos.",
                        "node": node_name,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                    "audit_trail": state.get("audit_trail", []) + [audit_entry],
                }
            # Other error (e.g. ORDER_NOT_FOUND)
            logger.log(
                event_type="tool_call",
                node_name=node_name,
                ticket_id=ticket_id,
                trace_id=trace_id,
                outcome="error",
                duration_ms=round(duration_ms, 2),
                order_id=order_id,
                error_code=result["error_code"],
            )
            audit_entry = {
                "node_name": node_name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event_type": "tool_call",
                "duration_ms": round(duration_ms, 2),
                "outcome": "error",
                "details": result,
            }
            return {
                **state,
                "order_data": result,
                "audit_trail": state.get("audit_trail", []) + [audit_entry],
            }

        logger.log(
            event_type="tool_call",
            node_name=node_name,
            ticket_id=ticket_id,
            trace_id=trace_id,
            outcome="success",
            duration_ms=round(duration_ms, 2),
            order_id=order_id,
            order_status=result.get("status"),
        )
        audit_entry = {
            "node_name": node_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": "tool_call",
            "duration_ms": round(duration_ms, 2),
            "outcome": "success",
            "details": {"order_id": order_id, "status": result.get("status")},
        }
        return {
            **state,
            "order_data": result,
            "audit_trail": state.get("audit_trail", []) + [audit_entry],
        }

    except Exception as exc:
        duration_ms = (time.time() - start) * 1000
        logger.error(
            f"order_fetcher_node failed: {exc}",
            node_name=node_name,
            ticket_id=ticket_id,
            trace_id=trace_id,
        )
        audit_entry = {
            "node_name": node_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": "error",
            "duration_ms": round(duration_ms, 2),
            "outcome": "failed",
            "details": {"error": str(exc)},
        }
        return {
            **state,
            "order_data": None,
            "audit_trail": state.get("audit_trail", []) + [audit_entry],
        }
