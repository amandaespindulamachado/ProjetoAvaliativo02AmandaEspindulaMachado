"""Response Generator node — LLM generates customer response and decides action."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone

from app.agent.state import AgentState, AuditEntry
from app.observability.audit_logger import get_audit_logger


# Expose ChatOpenAI at module level so tests can patch it
try:
    from langchain_openai import ChatOpenAI
except Exception:  # pragma: no cover - fallback for test environments
    ChatOpenAI = None


def response_generator_node(state: AgentState) -> AgentState:
    """Generate customer-facing response using LLM with RAG context and order data."""
    logger = get_audit_logger()
    start = time.time()
    node_name = "response_generator"
    ticket_id = state.get("ticket_id", "unknown")
    trace_id = state.get("trace_id", "unknown")

    category = state.get("category", "duvida_produto") or "duvida_produto"
    intent = state.get("intent", "") or ""
    order_data = state.get("order_data")
    rag_context = state.get("rag_context") or []
    session_history = state.get("session_history") or []
    customer_id = state.get("customer_id", "unknown") or "unknown"
    approval_status = state.get("approval_status")

    # Format context strings
    order_data_str = json.dumps(order_data, ensure_ascii=False, default=str) if order_data else "Dados do pedido não disponíveis."
    rag_str = "\n\n".join(
        f"[{i+1}] {doc.get('title','')}\n{doc.get('content','')}"
        for i, doc in enumerate(rag_context)
    ) if rag_context else "Nenhum documento relevante encontrado."
    history_str = json.dumps(session_history, ensure_ascii=False) if session_history else "[]"

    # If approval was rejected or expired, generate appropriate response
    if approval_status in ("rejected", "expired"):
        reason = "rejeitada pelo aprovador" if approval_status == "rejected" else "expirada por inatividade"
        response_text = (
            f"Sua solicitação não pôde ser processada pois a aprovação foi {reason}. "
            "Se desejar, você pode fazer uma nova solicitação."
        )
        duration_ms = (time.time() - start) * 1000
        audit_entry: AuditEntry = {
            "node_name": node_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": "node_end",
            "duration_ms": round(duration_ms, 2),
            "outcome": "success",
            "details": {"approval_status": approval_status, "response_type": "rejection"},
        }
        return {
            **state,
            "response": response_text,
            "requires_approval": False,
            "audit_trail": state.get("audit_trail", []) + [audit_entry],
        }

    try:
        # Prefer module-level `ChatOpenAI` (allows tests to patch it).
        if ChatOpenAI is None:
            from importlib import import_module

            mod = import_module("langchain_openai")
            ChatOpenAIClass = getattr(mod, "ChatOpenAI")
        else:
            ChatOpenAIClass = ChatOpenAI

        from app.agent.prompt_loader import format_prompt, load_prompt

        model = os.getenv("LLM_MODEL", "gpt-4o-mini")
        llm = ChatOpenAIClass(model=model, temperature=0.3)

        template = load_prompt("response_generator")
        prompt = format_prompt(
            template,
            category=category,
            intent=intent,
            order_data=order_data_str,
            rag_context=rag_str,
            session_history=history_str,
            customer_id=customer_id,
            ticket_id=ticket_id,
        )

        llm_start = time.time()
        response = llm.invoke(prompt)
        llm_ms = (time.time() - llm_start) * 1000

        raw = response.content.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        # Strip trailing ```
        raw = raw.rstrip("`").strip()

        data = json.loads(raw)
        response_text = data.get("response", "Não conseguimos processar sua solicitação no momento.")
        requires_approval = bool(data.get("requires_approval", False))
        action_requested = data.get("action_requested", "none")
        action_params = data.get("action_params", {})

        # Safety: destructive actions ALWAYS require approval
        if action_requested in ("cancel_order", "issue_refund"):
            requires_approval = True

        tokens_in = None
        tokens_out = None
        if hasattr(response, "usage_metadata") and response.usage_metadata:
            tokens_in = response.usage_metadata.get("input_tokens")
            tokens_out = response.usage_metadata.get("output_tokens")

        duration_ms = (time.time() - start) * 1000

        logger.log(
            event_type="llm_call",
            node_name=node_name,
            ticket_id=ticket_id,
            trace_id=trace_id,
            outcome="success",
            duration_ms=round(duration_ms, 2),
            llm_model=model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            requires_approval=requires_approval,
            action_requested=action_requested,
        )

        audit_entry = {
            "node_name": node_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": "node_end",
            "duration_ms": round(duration_ms, 2),
            "outcome": "success",
            "details": {
                "requires_approval": requires_approval,
                "action_requested": action_requested,
                "action_params": action_params,
            },
        }

        new_state = {
            **state,
            "response": response_text,
            "requires_approval": requires_approval,
            "audit_trail": state.get("audit_trail", []) + [audit_entry],
        }

        # Store action params for action_executor
        if action_requested != "none":
            new_state["intent"] = f"{action_requested}:{json.dumps(action_params)}"

        return new_state

    except Exception as exc:
        duration_ms = (time.time() - start) * 1000
        logger.error(
            f"response_generator_node failed: {exc}",
            node_name=node_name,
            ticket_id=ticket_id,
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
            "response": "Não conseguimos processar sua solicitação no momento. Por favor, tente novamente.",
            "requires_approval": False,
            "error_info": {
                "code": "RESPONSE_GENERATOR_ERROR",
                "message": str(exc),
                "node": node_name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            "audit_trail": state.get("audit_trail", []) + [audit_entry],
        }
