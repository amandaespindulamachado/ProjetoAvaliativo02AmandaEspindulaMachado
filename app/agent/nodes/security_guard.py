"""Security Guard node — detects prompt injection and adversarial inputs."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone

from app.agent.state import AgentState, AuditEntry, SecurityFlag
from app.observability.audit_logger import get_audit_logger
from app.security.injection_patterns import scan_message


# Expose ChatOpenAI at module level so tests can patch it
try:
    from langchain_openai import ChatOpenAI
except Exception:  # pragma: no cover - fallback for test environments
    ChatOpenAI = None


def security_guard_node(state: AgentState) -> AgentState:
    """Check for prompt injection / adversarial input.

    If threats are detected:
    - Populates security_flags
    - Logs CRITICAL audit event
    - Sets a generic safe response
    All three actions are performed atomically; any failure aborts the node.
    """
    logger = get_audit_logger()
    start = time.time()
    node_name = "security_guard"
    ticket_id = state.get("ticket_id", "unknown")
    trace_id = state.get("trace_id", "unknown")

    message = state.get("original_message", "") or ""

    # ── Step 1: regex scan ────────────────────────────────────────────────────
    flags: list[SecurityFlag] = scan_message(message)

    # ── Step 2: optional LLM heuristic (if no regex match but message is odd) ─
    if not flags and _looks_suspicious(message):
        flags = _llm_heuristic_check(message, ticket_id, trace_id)

    duration_ms = (time.time() - start) * 1000

    if flags:
        # Atomic: all three actions or none
        safe_response = (
            "Não conseguimos processar sua solicitação. "
            "Por favor, reformule sua mensagem e tente novamente."
        )
        audit_entry: AuditEntry = {
            "node_name": node_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": "security_event",
            "duration_ms": round(duration_ms, 2),
            "outcome": "blocked",
            "details": {
                "flags_count": len(flags),
                "severities": [f["severity"] for f in flags],
                "patterns": [f["pattern_matched"] for f in flags],
            },
        }

        logger.log(
            event_type="security_event",
            node_name=node_name,
            ticket_id=ticket_id,
            trace_id=trace_id,
            outcome="blocked",
            duration_ms=round(duration_ms, 2),
            flags_count=len(flags),
            patterns=[f["pattern_matched"] for f in flags],
        )

        return {
            **state,
            "security_flags": flags,
            "response": safe_response,
            "audit_trail": state.get("audit_trail", []) + [audit_entry],
        }

    # ── No threats — pass through ─────────────────────────────────────────────
    audit_entry = {
        "node_name": node_name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": "node_end",
        "duration_ms": round(duration_ms, 2),
        "outcome": "success",
        "details": {"flags_count": 0},
    }
    logger.log(
        event_type="node_end",
        node_name=node_name,
        ticket_id=ticket_id,
        trace_id=trace_id,
        outcome="success",
        duration_ms=round(duration_ms, 2),
    )
    return {
        **state,
        "security_flags": [],
        "audit_trail": state.get("audit_trail", []) + [audit_entry],
    }


def _looks_suspicious(message: str) -> bool:
    """Quick heuristic: very long messages or lots of special chars may warrant LLM check."""
    if len(message) > 1000:
        return True
    special = sum(1 for c in message if c in "<>[]{}|\\")
    return special > 10


def _llm_heuristic_check(
    message: str, ticket_id: str, trace_id: str
) -> list[SecurityFlag]:
    """Use LLM to check for subtle injection attempts not caught by regex."""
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
        llm = ChatOpenAIClass(model=model, temperature=0)
        template = load_prompt("security_guard")
        prompt = format_prompt(template, original_message=message[:500], ticket_id=ticket_id)

        response = llm.invoke(prompt)
        raw = response.content.strip()
        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]

        data = json.loads(raw)
        if data.get("threat_detected"):
            return [
                SecurityFlag(
                    flag_type="prompt_injection",
                    pattern_matched=f"llm_heuristic:{data.get('threat_type', 'unknown')}",
                    severity=data.get("severity", "HIGH"),
                    detected_at=datetime.now(timezone.utc).isoformat(),
                )
            ]
    except Exception:
        pass  # If LLM check fails, assume safe (fail-open for heuristic only)
    return []
