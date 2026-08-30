"""LangChain Tool wrapper for the Order Backend with validation, retry, and timeout."""
from __future__ import annotations

import asyncio
import re
from typing import Any, Optional, Type

from langchain.tools import BaseTool
from pydantic import BaseModel, Field, field_validator
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.tools.order_backend import (
    db_cancel_order,
    db_get_order,
    db_issue_refund,
    db_track_shipment,
)

ORDER_ID_PATTERN = re.compile(r"^ORD-[A-Z0-9]{8}$")
TIMEOUT_SECONDS: float = 5.0


# ── Input schemas ──────────────────────────────────────────────────────────────

class GetOrderInput(BaseModel):
    order_id: str = Field(..., description="ID do pedido (formato ORD-XXXXXXXX)")

    @field_validator("order_id")
    @classmethod
    def validate_order_id(cls, v: str) -> str:
        if not ORDER_ID_PATTERN.match(v):
            raise ValueError(f"order_id inválido: '{v}'. Formato esperado: ORD-XXXXXXXX")
        return v


class CancelOrderInput(BaseModel):
    order_id: str = Field(..., description="ID do pedido")
    reason: str = Field(..., min_length=5, description="Motivo do cancelamento")
    dry_run: bool = Field(default=True, description="Se True, simula sem executar")

    @field_validator("order_id")
    @classmethod
    def validate_order_id(cls, v: str) -> str:
        if not ORDER_ID_PATTERN.match(v):
            raise ValueError(f"order_id inválido: '{v}'")
        return v


class IssueRefundInput(BaseModel):
    order_id: str = Field(..., description="ID do pedido")
    amount: float = Field(..., gt=0, le=50000, description="Valor em BRL")
    reason: str = Field(..., min_length=5, description="Motivo do reembolso")
    dry_run: bool = Field(default=True, description="Se True, simula sem executar")

    @field_validator("order_id")
    @classmethod
    def validate_order_id(cls, v: str) -> str:
        if not ORDER_ID_PATTERN.match(v):
            raise ValueError(f"order_id inválido: '{v}'")
        return v


class TrackShipmentInput(BaseModel):
    order_id: str = Field(..., description="ID do pedido")

    @field_validator("order_id")
    @classmethod
    def validate_order_id(cls, v: str) -> str:
        if not ORDER_ID_PATTERN.match(v):
            raise ValueError(f"order_id inválido: '{v}'")
        return v


# ── Retry decorator (for transient HTTP errors — simulated here via exceptions) ─

def _with_retry(func):
    """Wrap a callable with exponential backoff retry (3 attempts, 1→2→4s, max 8s)."""
    return retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(TimeoutError),
        reraise=False,
    )(func)


def _call_with_timeout(fn, *args, **kwargs) -> dict[str, Any]:
    """Execute fn(*args, **kwargs) in a thread pool with TIMEOUT_SECONDS limit."""
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(fn, *args, **kwargs)
        try:
            return future.result(timeout=TIMEOUT_SECONDS)
        except concurrent.futures.TimeoutError as exc:
            raise TimeoutError(f"Order backend timed out after {TIMEOUT_SECONDS}s") from exc


# ── LangChain Tools ────────────────────────────────────────────────────────────

class GetOrderTool(BaseTool):
    name: str = "get_order"
    description: str = "Retorna os detalhes completos de um pedido pelo ID. Use para consultar status, itens e valores."
    args_schema: Type[BaseModel] = GetOrderInput

    def _run(self, order_id: str, **_: Any) -> dict[str, Any]:
        try:
            GetOrderInput(order_id=order_id)
        except Exception as exc:
            return {"error_code": "VALIDATION_ERROR", "error_message": str(exc), "order_id": order_id}
        try:
            return _with_retry(lambda: _call_with_timeout(db_get_order, order_id))()
        except TimeoutError:
            return {"error_code": "TIMEOUT",
                    "error_message": "O sistema de pedidos está temporariamente indisponível. Por favor, tente novamente em alguns minutos.",
                    "order_id": order_id}
        except Exception as exc:
            return {"error_code": "BACKEND_ERROR", "error_message": str(exc), "order_id": order_id}

    async def _arun(self, order_id: str, **kwargs: Any) -> dict[str, Any]:
        return await asyncio.to_thread(self._run, order_id, **kwargs)


class CancelOrderTool(BaseTool):
    name: str = "cancel_order"
    description: str = "Cancela um pedido. REQUER aprovação prévia do human_approver. Use dry_run=True para simular."
    args_schema: Type[BaseModel] = CancelOrderInput

    def _run(self, order_id: str, reason: str, dry_run: bool = True, **_: Any) -> dict[str, Any]:
        try:
            CancelOrderInput(order_id=order_id, reason=reason, dry_run=dry_run)
        except Exception as exc:
            return {"error_code": "VALIDATION_ERROR", "error_message": str(exc)}
        if dry_run:
            order = db_get_order(order_id)
            if "error_code" in order:
                return order
            return {"dry_run": True, "order_id": order_id, "action": "cancel_order",
                    "would_cancel": True, "refund_due": order.get("total_amount"),
                    "message": f"[SIMULAÇÃO] Pedido {order_id} seria cancelado. Motivo: {reason}"}
        try:
            return _with_retry(lambda: _call_with_timeout(db_cancel_order, order_id, reason))()
        except TimeoutError:
            return {"error_code": "TIMEOUT",
                    "error_message": "O sistema de pedidos está temporariamente indisponível. Por favor, tente novamente em alguns minutos."}
        except Exception as exc:
            return {"error_code": "BACKEND_ERROR", "error_message": str(exc)}

    async def _arun(self, order_id: str, reason: str, dry_run: bool = True, **kwargs: Any) -> dict[str, Any]:
        return await asyncio.to_thread(self._run, order_id, reason, dry_run, **kwargs)


class IssueRefundTool(BaseTool):
    name: str = "issue_refund"
    description: str = "Emite reembolso para um pedido. REQUER aprovação prévia do human_approver. Use dry_run=True para simular."
    args_schema: Type[BaseModel] = IssueRefundInput

    def _run(self, order_id: str, amount: float, reason: str, dry_run: bool = True, **_: Any) -> dict[str, Any]:
        try:
            IssueRefundInput(order_id=order_id, amount=amount, reason=reason, dry_run=dry_run)
        except Exception as exc:
            return {"error_code": "VALIDATION_ERROR", "error_message": str(exc)}
        if dry_run:
            order = db_get_order(order_id)
            if "error_code" in order:
                return order
            return {"dry_run": True, "order_id": order_id, "action": "issue_refund",
                    "amount": amount, "would_refund": True,
                    "message": f"[SIMULAÇÃO] Reembolso de R${amount:.2f} seria emitido para {order_id}. Motivo: {reason}"}
        try:
            return _with_retry(lambda: _call_with_timeout(db_issue_refund, order_id, amount, reason))()
        except TimeoutError:
            return {"error_code": "TIMEOUT",
                    "error_message": "O sistema de pedidos está temporariamente indisponível. Por favor, tente novamente em alguns minutos."}
        except Exception as exc:
            return {"error_code": "BACKEND_ERROR", "error_message": str(exc)}

    async def _arun(self, order_id: str, amount: float, reason: str, dry_run: bool = True, **kwargs: Any) -> dict[str, Any]:
        return await asyncio.to_thread(self._run, order_id, amount, reason, dry_run, **kwargs)


class TrackShipmentTool(BaseTool):
    name: str = "track_shipment"
    description: str = "Rastreia o status de entrega de um pedido pelo ID."
    args_schema: Type[BaseModel] = TrackShipmentInput

    def _run(self, order_id: str, **_: Any) -> dict[str, Any]:
        try:
            TrackShipmentInput(order_id=order_id)
        except Exception as exc:
            return {"error_code": "VALIDATION_ERROR", "error_message": str(exc)}
        try:
            return _with_retry(lambda: _call_with_timeout(db_track_shipment, order_id))()
        except TimeoutError:
            return {"error_code": "TIMEOUT",
                    "error_message": "O sistema de pedidos está temporariamente indisponível. Por favor, tente novamente em alguns minutos."}
        except Exception as exc:
            return {"error_code": "BACKEND_ERROR", "error_message": str(exc)}

    async def _arun(self, order_id: str, **kwargs: Any) -> dict[str, Any]:
        return await asyncio.to_thread(self._run, order_id, **kwargs)


def get_order_tools() -> list[BaseTool]:
    """Return all Order Tool instances."""
    return [GetOrderTool(), CancelOrderTool(), IssueRefundTool(), TrackShipmentTool()]
