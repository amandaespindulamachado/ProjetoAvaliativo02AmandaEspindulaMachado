"""Simulated order backend database for the e-commerce support agent."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

# ── Orders DB ─────────────────────────────────────────────────────────────────
ORDERS_DB: dict[str, dict[str, Any]] = {
    "ORD-A1B2C3D4": {
        "order_id": "ORD-A1B2C3D4",
        "customer_id": "CUST-001",
        "status": "confirmado",
        "total_amount": 359.90,
        "items": [
            {"product_id": "PROD-X1", "product_name": "Tênis Running Pro",
             "quantity": 1, "unit_price": 359.90},
        ],
        "created_at": "2025-07-10T10:00:00Z",
        "updated_at": "2025-07-10T10:05:00Z",
    },
    "ORD-E5F6G7H8": {
        "order_id": "ORD-E5F6G7H8",
        "customer_id": "CUST-002",
        "status": "enviado",
        "total_amount": 129.50,
        "items": [
            {"product_id": "PROD-Y2", "product_name": "Mochila Urbana 20L",
             "quantity": 1, "unit_price": 129.50},
        ],
        "created_at": "2025-07-08T14:00:00Z",
        "updated_at": "2025-07-11T09:30:00Z",
    },
    "ORD-I9J0K1L2": {
        "order_id": "ORD-I9J0K1L2",
        "customer_id": "CUST-003",
        "status": "pendente",
        "total_amount": 799.00,
        "items": [
            {"product_id": "PROD-Z3", "product_name": "Notebook Ultrafino",
             "quantity": 1, "unit_price": 799.00},
        ],
        "created_at": "2025-07-15T08:30:00Z",
        "updated_at": "2025-07-15T08:30:00Z",
    },
    "ORD-M3N4O5P6": {
        "order_id": "ORD-M3N4O5P6",
        "customer_id": "CUST-001",
        "status": "entregue",
        "total_amount": 89.90,
        "items": [
            {"product_id": "PROD-W4", "product_name": "Camiseta Esportiva",
             "quantity": 2, "unit_price": 44.95},
        ],
        "created_at": "2025-07-01T10:00:00Z",
        "updated_at": "2025-07-05T16:00:00Z",
    },
    "ORD-Q7R8S9T0": {
        "order_id": "ORD-Q7R8S9T0",
        "customer_id": "CUST-004",
        "status": "cancelado",
        "total_amount": 250.00,
        "items": [
            {"product_id": "PROD-V5", "product_name": "Fone de Ouvido BT",
             "quantity": 1, "unit_price": 250.00},
        ],
        "created_at": "2025-07-12T11:00:00Z",
        "updated_at": "2025-07-13T09:00:00Z",
    },
}

# ── Shipment Tracking DB ──────────────────────────────────────────────────────
SHIPMENT_DB: dict[str, dict[str, Any]] = {
    "ORD-E5F6G7H8": {
        "order_id": "ORD-E5F6G7H8",
        "tracking_code": "BR123456789BR",
        "carrier": "Correios",
        "current_status": "Em trânsito",
        "estimated_date": "2025-07-20",
        "events": [
            {"timestamp": "2025-07-11T09:30:00Z", "location": "São Paulo, SP",
             "status": "Postado", "description": "Objeto postado"},
            {"timestamp": "2025-07-12T14:00:00Z", "location": "Campinas, SP",
             "status": "Em trânsito", "description": "Objeto em trânsito para destino"},
        ],
    },
    "ORD-M3N4O5P6": {
        "order_id": "ORD-M3N4O5P6",
        "tracking_code": "BR987654321BR",
        "carrier": "JadLog",
        "current_status": "Entregue",
        "estimated_date": "2025-07-05",
        "events": [
            {"timestamp": "2025-07-02T10:00:00Z", "location": "Rio de Janeiro, RJ",
             "status": "Postado", "description": "Objeto postado"},
            {"timestamp": "2025-07-05T16:00:00Z", "location": "Niterói, RJ",
             "status": "Entregue", "description": "Objeto entregue ao destinatário"},
        ],
    },
}


def db_get_order(order_id: str) -> dict[str, Any]:
    """Return order data or error dict."""
    order = ORDERS_DB.get(order_id)
    if order is None:
        return {"error_code": "ORDER_NOT_FOUND",
                "error_message": f"Pedido '{order_id}' não encontrado.", "order_id": order_id}
    return deepcopy(order)


def db_cancel_order(order_id: str, reason: str) -> dict[str, Any]:
    """Cancel an order (simulation — does not persist between requests)."""
    order = ORDERS_DB.get(order_id)
    if order is None:
        return {"error_code": "ORDER_NOT_FOUND",
                "error_message": f"Pedido '{order_id}' não encontrado.", "order_id": order_id}
    if order["status"] in ("cancelado", "entregue"):
        return {"error_code": "CANNOT_CANCEL",
                "error_message": f"Pedido com status '{order['status']}' não pode ser cancelado.",
                "order_id": order_id}
    return {
        "order_id": order_id,
        "cancelled": True,
        "message": f"Pedido {order_id} cancelado com sucesso. Motivo: {reason}",
        "refund_due": order["total_amount"],
    }


def db_issue_refund(order_id: str, amount: float, reason: str) -> dict[str, Any]:
    """Issue a refund (simulation)."""
    order = ORDERS_DB.get(order_id)
    if order is None:
        return {"error_code": "ORDER_NOT_FOUND",
                "error_message": f"Pedido '{order_id}' não encontrado.", "order_id": order_id}
    if amount > order["total_amount"]:
        return {"error_code": "INVALID_AMOUNT",
                "error_message": f"Valor {amount} excede total do pedido {order['total_amount']}.",
                "order_id": order_id}
    now = datetime.now(timezone.utc).isoformat()
    return {
        "order_id": order_id,
        "refund_id": f"REF-{order_id[-8:]}",
        "amount": amount,
        "status": "processando",
        "estimated_at": now,
    }


def db_track_shipment(order_id: str) -> dict[str, Any]:
    """Return shipment tracking data."""
    shipment = SHIPMENT_DB.get(order_id)
    if shipment is None:
        order = ORDERS_DB.get(order_id)
        if order is None:
            return {"error_code": "ORDER_NOT_FOUND",
                    "error_message": f"Pedido '{order_id}' não encontrado.", "order_id": order_id}
        return {"error_code": "TRACKING_NOT_AVAILABLE",
                "error_message": f"Rastreamento não disponível para pedido '{order_id}' (status: {order['status']}).",
                "order_id": order_id}
    return deepcopy(shipment)
