from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.data.models import Order
from app.domain.agreement_rules import AgreementOverrides


@dataclass(frozen=True)
class CancellationDecision:
    eligible: bool
    fee_inr: int | None
    reason: str
    workflow: str | None = None
    elapsed_minutes: float | None = None
    override_applied: bool = False


def calculate_cancellation(order: Order, agreement: AgreementOverrides | None = None) -> CancellationDecision:
    if order.status == "DRAFT":
        return CancellationDecision(True, 0, "DRAFT shipments may be cancelled without a fee.")
    if order.status == "PICKED_UP":
        return CancellationDecision(False, None, "The shipment is already PICKED_UP and cannot be normally cancelled.", "return-to-origin")
    if order.status == "DELIVERED":
        return CancellationDecision(False, None, "DELIVERED shipments cannot be cancelled.")
    if order.status != "BOOKED":
        return CancellationDecision(False, None, f"Cancellation is not supported for status {order.status}.")
    if agreement and agreement.cancellation_fee_waived:
        return CancellationDecision(True, 0, "The active customer agreement waives the cancellation fee for BOOKED shipments before pickup.", override_applied=True)
    if not order.cancellation_requested_at:
        return CancellationDecision(False, None, "The cancellation request time is missing, so the 30-minute fee window cannot be evaluated.")
    elapsed = (order.cancellation_requested_at - order.booked_at).total_seconds() / 60
    fee = 0 if elapsed <= 30 else 250
    return CancellationDecision(True, fee, f"The current SOP allows cancellation before pickup; the request was {elapsed:g} minutes after booking, so the applicable fee is INR {fee}.", elapsed_minutes=elapsed)
