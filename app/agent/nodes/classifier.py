"""Classifier node — LLM-based ticket categorization."""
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


def classifier_node(state: AgentState) -> AgentState:
    """Classify ticket category and extract intent using LLM."""
    logger = get_audit_logger()
    start = time.time()
    node_name = "classifier"
    ticket_id = state.get("ticket_id", "unknown")
    trace_id = state.get("trace_id", "unknown")

    message = state.get("original_message", "") or ""
    customer_id = state.get("customer_id", "unknown") or "unknown"
    session_history = state.get("session_history") or []
    history_str = json.dumps(session_history, ensure_ascii=False) if session_history else "[]"

    try:
        # Prefer module-level `ChatOpenAI` (allows tests to patch it).
        # Import into a local name if module-level symbol is not present to
        # avoid creating a local variable that shadows the module-level one.
        if ChatOpenAI is None:
            from importlib import import_module

            mod = import_module("langchain_openai")
            ChatOpenAIClass = getattr(mod, "ChatOpenAI")
        else:
            ChatOpenAIClass = ChatOpenAI

        from app.agent.prompt_loader import format_prompt, load_prompt

        model = os.getenv("LLM_MODEL", "gpt-4o-mini")
        llm = ChatOpenAIClass(model=model, temperature=0)

        template = load_prompt("classifier")
        prompt = format_prompt(
            template,
            original_message=message,
            session_history=history_str,
            customer_id=customer_id,
        )

        llm_start = time.time()
        response = llm.invoke(prompt)
        llm_ms = (time.time() - llm_start) * 1000

        raw = response.content.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]

        data = json.loads(raw)
        category = data.get("category", "duvida_produto")
        intent = data.get("intent", "")
        order_id = data.get("order_id") or state.get("order_id")

        usage = getattr(response, "usage_metadata", None)
        tokens_in = usage.get("input_tokens") if isinstance(usage, dict) else None
        tokens_out = usage.get("output_tokens") if isinstance(usage, dict) else None

        duration_ms = (time.time() - start) * 1000

        logger.log(
            event_type="node_end",
            node_name=node_name,
            ticket_id=ticket_id,
            trace_id=trace_id,
            outcome="success",
            duration_ms=round(duration_ms, 2),
            llm_model=model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            category=category,
            intent=intent,
        )

        audit_entry: AuditEntry = {
            "node_name": node_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": "node_end",
            "duration_ms": round(duration_ms, 2),
            "outcome": "success",
            "details": {"category": category, "intent": intent, "order_id": order_id},
        }

        return {
            **state,
            "category": category,
            "intent": intent,
            "order_id": order_id,
            "audit_trail": state.get("audit_trail", []) + [audit_entry],
        }

    except Exception as exc:
        duration_ms = (time.time() - start) * 1000
        logger.error(
            f"classifier_node failed: {exc}",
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
            "category": "duvida_produto",
            "intent": "não foi possível classificar",
            "error_info": {"code": "CLASSIFIER_ERROR", "message": str(exc), "node": node_name,
                           "timestamp": datetime.now(timezone.utc).isoformat()},
            "audit_trail": state.get("audit_trail", []) + [audit_entry],
        }
