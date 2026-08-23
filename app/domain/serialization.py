from __future__ import annotations

from datetime import datetime
from typing import Any


def iso(value: datetime | None) -> str | None:
    return value.isoformat(sep=" ") if value else None


def account_dict(account: Any) -> dict[str, Any]:
    return {k: getattr(account, k) for k in ("account_id", "account_name", "plan", "status", "csm", "contract_file", "premium_support", "notes")}


def order_dict(order: Any) -> dict[str, Any]:
    return {
        "order_id": order.order_id, "account_id": order.account_id, "carrier": order.carrier,
        "status": order.status, "booked_at": iso(order.booked_at),
        "pickup_window_start": iso(order.pickup_window_start), "pickup_window_end": iso(order.pickup_window_end),
        "pickup_actual_at": iso(order.pickup_actual_at), "shipment_fee_inr": order.shipment_fee_inr,
        "carrier_fault": order.carrier_fault, "customer_fault": order.customer_fault,
        "cancellation_requested_at": iso(order.cancellation_requested_at), "notes": order.notes,
    }


def ticket_dict(ticket: Any) -> dict[str, Any]:
    return {
        "ticket_id": ticket.ticket_id, "account_id": ticket.account_id, "created_at": iso(ticket.created_at),
        "status": ticket.status, "subject": ticket.subject, "description": ticket.description,
        "channel": ticket.channel, "assigned_to": ticket.assigned_to,
        "last_customer_message_at": iso(ticket.last_customer_message_at),
        "historical_resolution": ticket.historical_resolution,
    }

