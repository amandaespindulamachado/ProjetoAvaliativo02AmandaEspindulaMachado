"""Role-based access control for Order Tool operations."""
from __future__ import annotations

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "agent": {
        "get_order",
        "track_shipment",
    },
    "human_approver": {
        "get_order",
        "track_shipment",
        "cancel_order",
        "issue_refund",
    },
    "admin": {
        "get_order",
        "track_shipment",
        "cancel_order",
        "issue_refund",
        "list_orders",
        "override_approval",
    },
}


def check_permission(role: str, operation: str) -> bool:
    """Return True if the given role is allowed to perform the operation."""
    return operation in ROLE_PERMISSIONS.get(role, set())


def get_required_role(operation: str) -> str:
    """Return the minimum role name required for an operation."""
    for role in ("agent", "human_approver", "admin"):
        if operation in ROLE_PERMISSIONS.get(role, set()):
            return role
    return "admin"
