"""Approval endpoint — human decision for destructive actions."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.auth import verify_api_key
from app.api.routers.tickets import _state_to_response, _tickets
from app.api.schemas import ApprovalRequest, ApprovalResponse
from app.observability.audit_logger import get_audit_logger

router = APIRouter()


@router.post(
    "/tickets/{ticket_id}/approve",
    response_model=ApprovalResponse,
    dependencies=[Depends(verify_api_key)],
)
async def submit_approval(ticket_id: str, req: ApprovalRequest, request: Request):
    """Submit human approval decision for a pending destructive action."""
    logger = get_audit_logger()
    graph = getattr(request.app.state, "graph", None)

    if ticket_id not in _tickets:
        raise HTTPException(status_code=404, detail=f"Ticket '{ticket_id}' não encontrado.")

    if graph is None:
        raise HTTPException(status_code=503, detail="Agent graph not initialized.")

    config = {"configurable": {"thread_id": ticket_id}}

    try:
        # Get current state
        snapshot = graph.get_state(config)
        if not snapshot or not snapshot.values:
            raise HTTPException(status_code=404, detail="Estado do ticket não encontrado.")

        current_state = snapshot.values
        meta = _tickets[ticket_id]

        # Validate that approval is actually pending
        if current_state.get("approval_status") not in (None, "pending"):
            raise HTTPException(
                status_code=409,
                detail=f"Ticket não está aguardando aprovação (status: {current_state.get('approval_status')}).",
            )

        # Update state with decision
        graph.update_state(
            config,
            {
                "approval_status": req.decision,
                "approved_by": req.approver_id,
            },
        )

        # Resume graph execution
        final_state = None
        async for chunk in graph.astream(None, config=config):
            for _, node_state in chunk.items():
                final_state = node_state

        processed_at = datetime.now(timezone.utc).isoformat()

        logger.log(
            event_type="approval_received",
            node_name="approval_api",
            ticket_id=ticket_id,
            trace_id=current_state.get("trace_id", ""),
            outcome=req.decision,
            approved_by=req.approver_id,
        )

        return ApprovalResponse(
            ticket_id=ticket_id,
            decision=req.decision,
            approved_by=req.approver_id,
            processed_at=processed_at,
        )

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Approval submission failed: {exc}", ticket_id=ticket_id)
        raise HTTPException(status_code=500, detail=f"Erro ao processar aprovação: {exc}")
