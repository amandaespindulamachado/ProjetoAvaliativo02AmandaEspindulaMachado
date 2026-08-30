"""Action Executor node — executes approved destructive actions."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone

from app.agent.state import AgentState, AuditEntry
from app.observability.audit_logger import get_audit_logger
from app.security.rate_limiter import get_rate_limiter
from app.security.role_guard import check_permission


def action_executor_node(state: AgentState) -> AgentState:
    """Execute approved action after verifying role, approval, and rate limit."""
    logger = get_audit_logger()
    start = time.time()
    node_name = "action_executor"
    ticket_id = state.get("ticket_id", "unknown")
    trace_id = state.get("trace_id", "unknown")

    approval_status = state.get("approval_status")
    approved_by = state.get("approved_by")
    intent = state.get("intent", "") or ""
    order_id = state.get("order_id")

    # ── 1. Re-validate approval (no bypass) ───────────────────────────────────
    if approval_status != "approved":
        return _block(state, node_name, "PERMISSION_DENIED",
                      "Ação destrutiva requer aprovação prévia do aprovador humano.",
                      logger, ticket_id, trace_id, start)

    # ── 2. Role check ─────────────────────────────────────────────────────────
    role = "human_approver"  # approved_by always acts as human_approver
    action = _extract_action(intent)

    if action in ("cancel_order", "issue_refund"):
        if not check_permission(role, action):
            return _block(state, node_name, "PERMISSION_DENIED",
                          f"Papel '{role}' não tem permissão para '{action}'.",
                          logger, ticket_id, trace_id, start)

    # ── 3. Rate limiter ───────────────────────────────────────────────────────
    if action in ("cancel_order", "issue_refund"):
        limiter = get_rate_limiter()
        allowed, retry_after = limiter.check_and_record()
        if not allowed:
            return _block(
                state, node_name, "RATE_LIMIT_EXCEEDED",
                f"Limite de ações destrutivas atingido. Tente novamente em {retry_after} segundos.",
                logger, ticket_id, trace_id, start,
                extra={"retry_after_seconds": retry_after},
            )

    # ── 4. Execute action ─────────────────────────────────────────────────────
    result = _execute_action(action, intent, order_id)

    # ── 5. Dispatch webhook to n8n ────────────────────────────────────────────
    _dispatch_webhook(ticket_id, action, state.get("customer_id"), approved_by)

    duration_ms = (time.time() - start) * 1000
    logger.log(
        event_type="node_end",
        node_name=node_name,
        ticket_id=ticket_id,
        trace_id=trace_id,
        outcome="success",
        duration_ms=round(duration_ms, 2),
        action=action,
        order_id=order_id,
        approved_by=approved_by,
    )

    audit_entry: AuditEntry = {
        "node_name": node_name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": "node_end",
        "duration_ms": round(duration_ms, 2),
        "outcome": "success",
        "details": {"action": action, "result": result, "approved_by": approved_by},
    }

    # Build final response message
    response = _build_response(action, result)

    return {
        **state,
        "response": response,
        "order_data": result if not result.get("error_code") else state.get("order_data"),
        "audit_trail": state.get("audit_trail", []) + [audit_entry],
    }


def _extract_action(intent: str) -> str:
    """Extract action name from intent string (format: 'action_name:{params}')."""
    if ":" in intent:
        return intent.split(":")[0]
    if "cancel" in intent.lower():
        return "cancel_order"
    if "refund" in intent.lower() or "reembolso" in intent.lower():
        return "issue_refund"
    return "none"


def _execute_action(action: str, intent: str, order_id: str | None) -> dict:
    """Execute the action via Order Tool in real (non-dry-run) mode."""
    from app.tools.order_tool import CancelOrderTool, IssueRefundTool

    try:
        params = {}
        if ":" in intent:
            try:
                params = json.loads(intent.split(":", 1)[1])
            except Exception:
                params = {}

        actual_order_id = params.get("order_id") or order_id or ""
        reason = params.get("reason", "Cancelamento solicitado pelo cliente")

        if action == "cancel_order":
            tool = CancelOrderTool()
            return tool._run(order_id=actual_order_id, reason=reason, dry_run=False)

        if action == "issue_refund":
            amount = float(params.get("amount") or 0)
            tool = IssueRefundTool()
            return tool._run(order_id=actual_order_id, amount=amount, reason=reason, dry_run=False)

    except Exception as exc:
        return {"error_code": "EXECUTION_ERROR", "error_message": str(exc)}

    return {"status": "no_action_required"}


def _build_response(action: str, result: dict) -> str:
    if result.get("error_code"):
        return f"Não foi possível executar a ação: {result.get('error_message', 'Erro desconhecido')}."
    if action == "cancel_order":
        return (
            "Seu pedido foi cancelado com sucesso! "
            f"O reembolso de R$ {result.get('refund_due', 0):.2f} será processado "
            "conforme os prazos informados pela nossa equipe."
        )
    if action == "issue_refund":
        return (
            f"Reembolso de R$ {result.get('amount', 0):.2f} solicitado com sucesso! "
            "O valor será creditado conforme o prazo da sua forma de pagamento."
        )
    return "Sua solicitação foi processada com sucesso!"


def _dispatch_webhook(ticket_id: str, action: str, customer_id: str | None, approved_by: str | None) -> None:
    """Send webhook event to n8n (fire-and-forget)."""
    import threading

    def _send() -> None:
        try:
            import httpx

            from app.observability.audit_logger import get_audit_logger as _log

            webhook_url = os.getenv("N8N_WEBHOOK_URL", "")
            if not webhook_url:
                return

            payload = {
                "ticket_id": ticket_id,
                "action_type": f"destructive_action_approved:{action}",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "customer_id": customer_id,
                "outcome": "approved",
                "approved_by": approved_by,
            }
            r = httpx.post(webhook_url, json=payload, timeout=30)
            _log().log(
                event_type="webhook_sent",
                node_name="action_executor",
                ticket_id=ticket_id,
                trace_id="",
                outcome="success",
                status_code=r.status_code,
            )
        except Exception as exc:
            try:
                from app.observability.audit_logger import get_audit_logger as _log2
                _log2().log(
                    event_type="webhook_failed",
                    node_name="action_executor",
                    ticket_id=ticket_id,
                    trace_id="",
                    outcome="failed",
                    error=str(exc),
                )
            except Exception:
                pass

    threading.Thread(target=_send, daemon=True).start()


def _block(state, node_name, code, message, logger, ticket_id, trace_id, start, extra=None):
    duration_ms = (time.time() - start) * 1000
    logger.log(
        event_type="node_end",
        node_name=node_name,
        ticket_id=ticket_id,
        trace_id=trace_id,
        outcome="blocked",
        duration_ms=round(duration_ms, 2),
        error_code=code,
    )
    audit_entry: AuditEntry = {
        "node_name": node_name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": "node_end",
        "duration_ms": round(duration_ms, 2),
        "outcome": "blocked",
        "details": {"error_code": code, "message": message, **(extra or {})},
    }
    return {
        **state,
        "response": message,
        "error_info": {
            "code": code, "message": message, "node": node_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **(extra or {}),
        },
        "audit_trail": state.get("audit_trail", []) + [audit_entry],
    }
