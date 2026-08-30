"""Unit tests for Order Tool validation, retry, and timeout."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app.tools.order_backend import db_get_order, db_cancel_order
from app.tools.order_tool import (
    CancelOrderInput,
    GetOrderInput,
    IssueRefundInput,
    TrackShipmentInput,
    GetOrderTool,
    CancelOrderTool,
    IssueRefundTool,
    TrackShipmentTool,
)


class TestInputValidation:
    def test_valid_order_id(self):
        inp = GetOrderInput(order_id="ORD-A1B2C3D4")
        assert inp.order_id == "ORD-A1B2C3D4"

    def test_invalid_order_id_format(self):
        with pytest.raises(Exception, match="order_id inválido"):
            GetOrderInput(order_id="INVALID-123")

    def test_invalid_order_id_lowercase(self):
        with pytest.raises(Exception):
            GetOrderInput(order_id="ord-a1b2c3d4")

    def test_cancel_reason_too_short(self):
        with pytest.raises(Exception):
            CancelOrderInput(order_id="ORD-A1B2C3D4", reason="ok")

    def test_refund_amount_zero(self):
        with pytest.raises(Exception):
            IssueRefundInput(order_id="ORD-A1B2C3D4", amount=0, reason="Motivo válido")

    def test_refund_amount_exceeds_limit(self):
        with pytest.raises(Exception):
            IssueRefundInput(order_id="ORD-A1B2C3D4", amount=100000, reason="Motivo")

    def test_valid_cancel_input(self):
        inp = CancelOrderInput(order_id="ORD-A1B2C3D4", reason="Desisti da compra")
        assert inp.dry_run is True  # default

    def test_valid_refund_input(self):
        inp = IssueRefundInput(order_id="ORD-A1B2C3D4", amount=150.0, reason="Produto com defeito")
        assert inp.amount == 150.0


class TestGetOrderTool:
    def test_get_existing_order(self):
        tool = GetOrderTool()
        result = tool._run(order_id="ORD-A1B2C3D4")
        assert result["order_id"] == "ORD-A1B2C3D4"
        assert "error_code" not in result

    def test_get_nonexistent_order(self):
        tool = GetOrderTool()
        result = tool._run(order_id="ORD-X9Y8Z7W6")
        assert result["error_code"] == "ORDER_NOT_FOUND"
        assert "error_message" in result

    def test_invalid_order_id_returns_error(self):
        tool = GetOrderTool()
        result = tool._run(order_id="BAD_ID")
        assert result["error_code"] == "VALIDATION_ERROR"


class TestCancelOrderTool:
    def test_cancel_dry_run(self):
        tool = CancelOrderTool()
        result = tool._run(order_id="ORD-A1B2C3D4", reason="Desisti da compra", dry_run=True)
        assert result.get("dry_run") is True
        assert "SIMULAÇÃO" in result.get("message", "")

    def test_cancel_real_confirmed_order(self):
        tool = CancelOrderTool()
        result = tool._run(order_id="ORD-A1B2C3D4", reason="Desisti da compra", dry_run=False)
        assert result.get("cancelled") is True

    def test_cancel_already_cancelled_order(self):
        tool = CancelOrderTool()
        result = tool._run(order_id="ORD-Q7R8S9T0", reason="Quero cancelar", dry_run=False)
        assert result["error_code"] == "CANNOT_CANCEL"


class TestBackend:
    def test_get_order_returns_copy(self):
        """Ensure backend returns a copy, not the original dict."""
        r1 = db_get_order("ORD-A1B2C3D4")
        r2 = db_get_order("ORD-A1B2C3D4")
        assert r1 == r2
        r1["status"] = "MODIFIED"
        r3 = db_get_order("ORD-A1B2C3D4")
        assert r3["status"] != "MODIFIED"

    def test_cancel_not_found(self):
        result = db_cancel_order("ORD-XXXXXXXX", "motivo")
        assert result["error_code"] == "ORDER_NOT_FOUND"
