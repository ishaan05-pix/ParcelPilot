from datetime import datetime

from app.data.models import Order
from app.domain.cancellation import calculate_cancellation
from app.domain.agreement_rules import AgreementOverrides
from app.domain.service_credit import calculate_service_credit
from app.domain.severity import classify_severity
from app.domain.sla import calculate_sla


def test_cancel_draft_without_fee():
    order = Order(order_id="x", account_id="a", status="DRAFT", booked_at=datetime(2026, 1, 1), shipment_fee_inr=100)
    assert calculate_cancellation(order).fee_inr == 0


def test_cancel_booked_after_window_fee():
    order = Order(order_id="x", account_id="ACCT-003", status="BOOKED", booked_at=datetime(2026, 1, 1, 9), cancellation_requested_at=datetime(2026, 1, 1, 10, 15), shipment_fee_inr=100)
    assert calculate_cancellation(order).fee_inr == 250


def test_northstar_agreement_waives_fee(db):
    from app.data.models import Order as OrderModel
    order = db.get(OrderModel, "ORD-1001")
    agreement = AgreementOverrides(cancellation_fee_waived=True)
    assert calculate_cancellation(order, agreement).fee_inr == 0
    assert calculate_cancellation(order, agreement).override_applied


def test_picked_up_requires_return_to_origin(db):
    from app.data.models import Order
    decision = calculate_cancellation(db.get(Order, "ORD-1002"))
    assert not decision.eligible and decision.workflow == "return-to-origin"


def test_lumenworks_credit_override(db):
    from app.data.models import Order
    agreement = AgreementOverrides(service_credit_threshold_hours=4, service_credit_amount_inr=300)
    decision = calculate_service_credit(db.get(Order, "ORD-2002"), datetime(2026, 8, 16, 11), agreement)
    assert decision.eligible and decision.credit_inr == 300 and decision.override_applied


def test_default_credit_cap():
    order = Order(order_id="x", account_id="ACCT-003", status="BOOKED", booked_at=datetime(2026, 1, 1), pickup_window_end=datetime(2026, 1, 1, 10), shipment_fee_inr=20000, carrier_fault=True, customer_fault=False)
    decision = calculate_service_credit(order, datetime(2026, 1, 1, 13))
    assert decision.credit_inr == 500


def test_unknown_fault_does_not_promise_credit():
    order = Order(order_id="x", account_id="ACCT-003", status="BOOKED", booked_at=datetime(2026, 1, 1), pickup_window_end=datetime(2026, 1, 1, 10), shipment_fee_inr=1000, carrier_fault=None, customer_fault=False)
    assert calculate_service_credit(order, datetime(2026, 1, 1, 13)).eligible is None


def test_p1_security():
    assert classify_severity("Production API key exposed publicly")[0] == "P1"


def test_p1_outage():
    assert classify_severity("Every user gets HTTP 500 when creating shipments")[0] == "P1"


def test_p2_bulk_upload():
    assert classify_severity("Bulk upload fails for large CSV")[0] == "P2"


def test_northstar_sla_override(db):
    from app.data.models import Account, Ticket
    ticket = db.get(Ticket, "TKT-501")
    account = db.get(Account, "ACCT-001")
    result = calculate_sla(account.plan, "P1", ticket.created_at, datetime(2026, 8, 16, 11), AgreementOverrides(sla_targets={"P1": (15, "minutes")}))
    assert result.target_value == 15 and result.target_unit == "minutes"


def test_lumenworks_sla_override(db):
    from app.data.models import Account, Ticket
    ticket = db.get(Ticket, "TKT-502")
    account = db.get(Account, "ACCT-002")
    result = calculate_sla(account.plan, "P2", ticket.created_at, datetime(2026, 8, 16, 11), AgreementOverrides(sla_targets={"P2": (4, "business_hours")}))
    assert result.target_value == 4 and result.target_unit == "business_hours"
