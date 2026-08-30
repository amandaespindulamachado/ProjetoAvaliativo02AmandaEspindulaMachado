"""Pydantic schemas for FastAPI request and response models."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class CreateTicketRequest(BaseModel):
    customer_id: str = Field(..., description="ID do cliente")
    message: str = Field(..., min_length=5, max_length=2000, description="Mensagem do cliente")
    order_id: Optional[str] = Field(None, description="ID do pedido referenciado (opcional)")
    session_id: Optional[str] = Field(None, description="ID da sessão para recuperar histórico")


class TicketStatusResponse(BaseModel):
    ticket_id: str
    status: Literal["processing", "awaiting_approval", "completed", "blocked"]
    category: Optional[str] = None
    intent: Optional[str] = None
    response: Optional[str] = None
    requires_approval: bool = False
    approval_status: Optional[str] = None
    security_flags: list[dict] = []
    created_at: str
    completed_at: Optional[str] = None
    trace_id: Optional[str] = None
    audit_trail: list[dict[str, Any]] = []
    error_info: Optional[dict[str, Any]] = None


class ApprovalRequest(BaseModel):
    decision: Literal["approved", "rejected"] = Field(..., description="Decisão do aprovador")
    approver_id: str = Field(..., description="ID do aprovador humano")
    notes: Optional[str] = Field(None, description="Observações opcionais")


class ApprovalResponse(BaseModel):
    ticket_id: str
    decision: str
    approved_by: str
    processed_at: str


class WebhookN8nPayload(BaseModel):
    event_type: str
    ticket_id: str
    data: dict[str, Any] = {}


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    uptime_seconds: Optional[int] = None
    component: Optional[str] = None
