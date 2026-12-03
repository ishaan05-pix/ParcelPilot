from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.data.models import Order
from app.domain.agreement_rules import AgreementOverrides


@dataclass(frozen=True)
class ServiceCreditDecision:
    eligible: bool | None
    credit_inr: int | None
    delay_hours: float | None
    threshold_hours: float
    reason: str
    approval_required: bool
    override_applied: bool = False


def calculate_service_credit(order: Order, snapshot_time: datetime, agreement: AgreementOverrides | None = None) -> ServiceCreditDecision:
    if not order.pickup_window_end:
        return ServiceCreditDecision(None, None, None, 2, "The scheduled pickup-window end is missing.", False)
    if order.carrier_fault is None:
        return ServiceCreditDecision(None, None, None, 2, "Carrier fault is unknown, so I cannot promise a service credit.", False)
    if order.customer_fault is None:
        return ServiceCreditDecision(None, None, None, 2, "Customer fault is unknown, so I cannot promise a service credit.", False)
    effective_time = order.pickup_actual_at or snapshot_time
    delay_hours = (effective_time - order.pickup_window_end).total_seconds() / 3600
    threshold = agreement.service_credit_threshold_hours if agreement and agreement.service_credit_threshold_hours is not None else 2
    if delay_hours <= 0:
        when = "was picked up within" if order.pickup_actual_at else "is still inside"
        return ServiceCreditDecision(False, 0, delay_hours, threshold, f"The order {when} its scheduled pickup window (ends {order.pickup_window_end:%Y-%m-%d %H:%M}), so no failed-pickup credit applies.", False)
    agreement_override = bool(agreement and (agreement.service_credit_threshold_hours is not None or agreement.service_credit_amount_inr is not None))
    if delay_hours <= threshold or not order.carrier_fault or order.customer_fault:
        return ServiceCreditDecision(False, 0, delay_hours, threshold, "The required delay, carrier-fault, and customer-fault conditions are not all satisfied.", False, agreement_override)
    if agreement and agreement.service_credit_amount_inr is not None:
        amount = agreement.service_credit_amount_inr
        reason = "The active customer agreement replaces the default failed-pickup credit terms."
        override = True
    else:
        amount = min(500, round(order.shipment_fee_inr * 0.10))
        reason = "The current SOP applies: the credit is the lower of INR 500 or 10% of the shipment fee."
        override = False
    if agreement and agreement.service_credit_cap_inr is not None:
        amount = min(amount, agreement.service_credit_cap_inr)
    if agreement and agreement.service_credit_monthly_cap_inr is not None:
        # No credit history exists in the data pack, so the monthly total cannot be checked here.
        reason += f" The active agreement caps aggregate service credits at INR {agreement.service_credit_monthly_cap_inr:,} per month; confirm the month's issued credits before applying."
    return ServiceCreditDecision(True, amount, delay_hours, threshold, reason, amount > 1000, override)
