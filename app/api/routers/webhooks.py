"""Webhook endpoint — receives inbound events from n8n."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.auth import verify_api_key
from app.api.schemas import WebhookN8nPayload
from app.observability.audit_logger import get_audit_logger

router = APIRouter()


@router.post("/webhook/n8n", dependencies=[Depends(verify_api_key)])
async def receive_n8n_webhook(payload: WebhookN8nPayload):
    """Receive inbound events from n8n automation flows."""
    logger = get_audit_logger()
    logger.log(
        event_type="webhook_received",
        node_name="webhook_n8n",
        ticket_id=payload.ticket_id,
        trace_id="",
        outcome="received",
        event_type_received=payload.event_type,
    )
    return {"status": "received", "ticket_id": payload.ticket_id}
