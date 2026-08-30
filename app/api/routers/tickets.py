"""Ticket creation and status endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.agent.state import AgentState
from app.api.auth import verify_api_key
from app.api.schemas import CreateTicketRequest, TicketStatusResponse
from app.observability.audit_logger import get_audit_logger

router = APIRouter()

# In-memory ticket registry (ticket_id → metadata)
_tickets: dict[str, dict[str, Any]] = {}


@router.post(
    "/tickets",
    response_model=TicketStatusResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_api_key)],
)
async def create_ticket(req: CreateTicketRequest, request: Request):
    """Create and asynchronously process a new support ticket."""
    logger = get_audit_logger()
    graph = getattr(request.app.state, "graph", None)
    checkpointer = getattr(request.app.state, "checkpointer", None)

    if graph is None:
        raise HTTPException(status_code=503, detail="Agent graph not initialized.")

    ticket_id = f"TKT-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    trace_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    # Build session history from previous tickets of same customer
    session_history = _get_session_history(req.customer_id, req.session_id)

    initial_state: AgentState = {
        "ticket_id": ticket_id,
        "customer_id": req.customer_id,
        "trace_id": trace_id,
        "category": None,
        "intent": None,
        "original_message": req.message,
        "order_id": req.order_id,
        "order_data": None,
        "rag_context": None,
        "response": None,
        "requires_approval": False,
        "approval_status": None,
        "approval_requested_at": None,
        "approved_by": None,
        "security_flags": [],
        "audit_trail": [],
        "session_history": session_history,
        "iteration_count": 0,
        "error_info": None,
    }

    # Register ticket
    _tickets[ticket_id] = {
        "initial_state": initial_state,
        "created_at": created_at,
        "customer_id": req.customer_id,
        "session_id": req.session_id,
    }

    config = {"configurable": {"thread_id": ticket_id}}

    try:
        # Run graph — will pause at human_approval_gate if needed
        final_state = None
        async for chunk in graph.astream(initial_state, config=config):
            for node_name, node_state in chunk.items():
                final_state = node_state

        if final_state is None:
            # Graph was interrupted (awaiting approval) — fetch persisted state
            if checkpointer:
                snapshot = graph.get_state(config)
                final_state = snapshot.values if snapshot else initial_state
            else:
                final_state = initial_state

    except Exception as exc:
        logger.error(f"Graph execution failed: {exc}", ticket_id=ticket_id)
        raise HTTPException(status_code=500, detail=f"Erro ao processar ticket: {exc}")

    return _state_to_response(ticket_id, final_state, created_at)


@router.get(
    "/tickets/{ticket_id}",
    response_model=TicketStatusResponse,
    dependencies=[Depends(verify_api_key)],
)
async def get_ticket(ticket_id: str, request: Request):
    """Return current state of a ticket."""
    graph = getattr(request.app.state, "graph", None)

    if ticket_id not in _tickets:
        raise HTTPException(status_code=404, detail=f"Ticket '{ticket_id}' não encontrado.")

    meta = _tickets[ticket_id]
    created_at = meta["created_at"]

    config = {"configurable": {"thread_id": ticket_id}}

    if graph:
        try:
            snapshot = graph.get_state(config)
            if snapshot and snapshot.values:
                return _state_to_response(ticket_id, snapshot.values, created_at)
        except Exception:
            pass

    return _state_to_response(ticket_id, meta["initial_state"], created_at)


def _state_to_response(
    ticket_id: str, state: dict, created_at: str
) -> TicketStatusResponse:
    """Convert AgentState dict to TicketStatusResponse."""
    flags = state.get("security_flags") or []
    requires_approval = state.get("requires_approval", False)
    approval_status = state.get("approval_status")
    response_text = state.get("response")
    error = state.get("error_info")

    if flags:
        ticket_status = "blocked"
    elif requires_approval and approval_status in (None, "pending"):
        ticket_status = "awaiting_approval"
    elif response_text:
        ticket_status = "completed"
    else:
        ticket_status = "processing"

    completed_at = None
    if ticket_status == "completed":
        trail = state.get("audit_trail") or []
        if trail:
            completed_at = trail[-1].get("timestamp")

    return TicketStatusResponse(
        ticket_id=ticket_id,
        status=ticket_status,
        category=state.get("category"),
        intent=state.get("intent"),
        response=response_text,
        requires_approval=requires_approval,
        approval_status=approval_status,
        security_flags=flags,
        created_at=created_at,
        completed_at=completed_at,
        trace_id=state.get("trace_id"),
        audit_trail=state.get("audit_trail") or [],
        error_info=error,
    )


def _get_session_history(customer_id: str, session_id: str | None) -> list[dict]:
    """Retrieve previous tickets from the same customer in current session."""
    history = []
    for tid, meta in _tickets.items():
        if meta.get("customer_id") == customer_id:
            if session_id and meta.get("session_id") == session_id:
                history.append({"ticket_id": tid, "created_at": meta["created_at"]})
            elif not session_id:
                history.append({"ticket_id": tid, "created_at": meta["created_at"]})
    return history[-5:]  # Last 5 interactions
