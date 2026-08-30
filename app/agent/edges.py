"""Edge routing functions for the LangGraph agent."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from app.agent.state import AgentState

MAX_ITERATIONS = 10


def route_after_security(
    state: AgentState,
) -> Literal["continue", "end"]:
    """Route after security_guard: end if flags present, else continue."""
    flags = state.get("security_flags") or []
    if flags:
        return "end"
    return "continue"


def route_after_response(
    state: AgentState,
) -> Literal["approval", "execute", "end"]:
    """Route after response_generator.

    - 'approval' → human_approval_gate (destructive action pending)
    - 'execute'  → action_executor (no approval needed)
    - 'end'      → END (error or simple informational response)
    """
    # Hard stop on max iterations
    count = state.get("iteration_count", 0)
    if count >= MAX_ITERATIONS:
        return "end"

    error = state.get("error_info")
    if error and error.get("code") in ("CLASSIFIER_ERROR", "RESPONSE_GENERATOR_ERROR"):
        return "end"

    requires_approval = state.get("requires_approval", False)
    if requires_approval:
        return "approval"

    # Check if there's a non-none action to execute
    intent = state.get("intent", "") or ""
    if intent.startswith("cancel_order:") or intent.startswith("issue_refund:"):
        return "execute"

    return "end"


def route_after_approval(
    state: AgentState,
) -> Literal["approved", "rejected", "expired", "pending"]:
    """Route after human_approval_gate based on approval_status."""
    status = state.get("approval_status") or "pending"
    if status == "approved":
        return "approved"
    if status == "rejected":
        return "rejected"
    if status == "expired":
        return "expired"
    return "pending"


def increment_iterations(state: AgentState) -> AgentState:
    """Increment iteration counter and trigger error if max reached."""
    count = (state.get("iteration_count") or 0) + 1
    if count >= MAX_ITERATIONS:
        return {
            **state,
            "iteration_count": count,
            "error_info": {
                "code": "MAX_ITERATIONS_EXCEEDED",
                "message": f"Limite de {MAX_ITERATIONS} iterações atingido.",
                "node": "loop_guard",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            "response": (
                "Não foi possível processar sua solicitação no momento. "
                "Por favor, entre em contato com o suporte."
            ),
        }
    return {**state, "iteration_count": count}
