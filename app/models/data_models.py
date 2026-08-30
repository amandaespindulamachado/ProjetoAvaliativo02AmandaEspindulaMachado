"""Pydantic data models for the e-commerce support agent."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class OrderItem(BaseModel):
    """Single item within an order."""

    product_id: str
    product_name: str
    quantity: int = Field(gt=0)
    unit_price: float = Field(gt=0)


class OrderData(BaseModel):
    """Full order information returned by Order Tool."""

    order_id: str
    customer_id: str
    status: Literal["pendente", "confirmado", "enviado", "entregue", "cancelado"]
    total_amount: float = Field(ge=0)
    items: list[OrderItem]
    created_at: datetime
    updated_at: datetime

    model_config = {"json_encoders": {datetime: lambda v: v.isoformat() + "Z"}}


class TicketResponse(BaseModel):
    """Response model for a support ticket."""

    ticket_id: str
    status: Literal["processing", "awaiting_approval", "completed", "blocked"]
    category: Optional[str] = None
    intent: Optional[str] = None
    response: Optional[str] = None
    requires_approval: bool = False
    approval_status: Optional[str] = None
    order_data: Optional[OrderData] = None
    created_at: str
    completed_at: Optional[str] = None
    trace_id: Optional[str] = None
    audit_trail: list[dict] = []


class AuditEntry(BaseModel):
    """Structured audit log entry emitted per node transition."""

    timestamp: str
    trace_id: str
    ticket_id: str
    node_name: str
    event_type: str
    duration_ms: Optional[float] = None
    outcome: str
    llm_model: Optional[str] = None
    tokens_in: Optional[int] = None
    tokens_out: Optional[int] = None
    details: Optional[dict[str, Any]] = None

    model_config = {"extra": "forbid"}


class SecurityFlag(BaseModel):
    """Security violation flag populated by Security_Guard node."""

    flag_type: str
    pattern_matched: str
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    detected_at: str


class WebhookEvent(BaseModel):
    """Event payload sent to n8n webhook after destructive action approval."""

    ticket_id: str
    action_type: str
    timestamp: str
    customer_id: Optional[str] = None
    outcome: str
    approved_by: Optional[str] = None
