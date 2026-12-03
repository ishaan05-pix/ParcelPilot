"""Regression tests for bugs fixed after the initial assessment submission."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.agent.graph import AgentEngine
from app.api import main as api
from app.core.security import get_user_context
from app.data.db import get_db
from app.data.ingest import embed_in_batches, parse_bool
from tests.conftest import FixtureProvider, FixtureRetriever


def _agent(db, user_id="user-northstar-001", provider=None):
    return AgentEngine(db, get_user_context(user_id), provider or FixtureProvider(), FixtureRetriever(db))


# --- Stale pending action -------------------------------------------------------------------

def test_pending_action_not_reattached_to_unrelated_reply(db):
    first = _agent(db).handle("Escalate TKT-501.")
    assert first["pending_action"]["status"] == "PROPOSED"
    follow_up = _agent(db).handle("Can Northstar cancel ORD-1001 without a cancellation fee?")
    assert follow_up["pending_action"] is None


# --- LLM failure must not lose the deterministic answer --------------------------------------

class FailingProvider(FixtureProvider):
    def complete(self, messages, tools=None):
        raise RuntimeError("provider down")


def test_synthesis_failure_returns_deterministic_draft(db):
    result = _agent(db, provider=FailingProvider()).handle("Can Northstar cancel ORD-1001 without a cancellation fee?")
    assert "INR 0" in result["answer"]


# --- Unknown fault flags stay unknown ---------------------------------------------------------

def test_parse_bool_blank_is_unknown_not_false():
    assert parse_bool("") is None
    assert parse_bool("   ") is None
    assert parse_bool("unknown") is None
    assert parse_bool(False) is False
    assert parse_bool("FALSE") is False
    assert parse_bool("True") is True


def test_embeddings_are_batched():
    calls = []

    class Recorder:
        def embed(self, inputs):
            calls.append(len(inputs))
            return [[0.0] for _ in inputs]

    vectors = embed_in_batches(Recorder(), [str(i) for i in range(40)], batch_size=16)
    assert len(vectors) == 40 and calls == [16, 16, 8]


# --- API: no default identities, no silent internal access -----------------------------------

def _client(db):
    api.app.dependency_overrides[get_db] = lambda: db
    return TestClient(api.app)  # not used as a context manager, so startup (Mistral/Qdrant) is skipped


def test_dashboard_requires_explicit_internal_user(db):
    client = _client(db)
    try:
        assert client.get("/api/internal/dashboard").status_code == 422
        assert client.get("/api/internal/dashboard", params={"user_id": "user-northstar-001"}).status_code == 403
        assert client.get("/api/internal/dashboard", params={"user_id": "user-support-001"}).status_code == 200
    finally:
        api.app.dependency_overrides.clear()


def test_chat_and_actions_require_user_id(db):
    client = _client(db)
    try:
        assert client.post("/api/chat", json={"message": "Show me ORD-1001"}).status_code == 422
        assert client.post("/api/actions/act_x/confirm", json={"confirmation": "yes"}).status_code == 422
        assert client.post("/api/actions/act_x/cancel", json={}).status_code == 422
    finally:
        api.app.dependency_overrides.clear()


def test_unknown_api_route_is_404_not_frontend(db):
    client = _client(db)
    try:
        assert client.get("/api/does-not-exist").status_code == 404
        assert client.get("/").status_code == 200
    finally:
        api.app.dependency_overrides.clear()


# --- Business-hour SLA accounting -------------------------------------------------------------

from datetime import datetime  # noqa: E402

from app.agent.planner import extract_intent  # noqa: E402
from app.domain.agreement_rules import AgreementOverrides  # noqa: E402
from app.domain.service_credit import calculate_service_credit  # noqa: E402
from app.domain.sla import BusinessCalendar, calculate_sla  # noqa: E402
from app.services.action_service import cancel_action, confirm_action  # noqa: E402

CAL = BusinessCalendar()


def test_business_hours_do_not_accrue_over_weekend():
    # Friday 17:00 -> Monday 10:00 is 1h (Fri) + 1h (Mon) of business time, not 65 wall-clock hours.
    result = calculate_sla("Growth", "P1", datetime(2026, 8, 14, 17), datetime(2026, 8, 17, 10), calendar=CAL)
    assert result.elapsed_minutes == 120 and result.business_time
    assert result.breached is False and result.risk is True


def test_business_target_breaches_after_business_time():
    result = calculate_sla("Growth", "P1", datetime(2026, 8, 17, 9), datetime(2026, 8, 17, 11, 30), calendar=CAL)
    assert result.breached


def test_24x7_minute_targets_stay_wall_clock():
    # Enterprise P1 is "30 minutes, 24x7": a Sunday ticket still breaches.
    result = calculate_sla("Enterprise", "P1", datetime(2026, 8, 16, 8, 30), datetime(2026, 8, 16, 11), calendar=CAL)
    assert result.breached and not result.business_time


def test_business_day_uses_business_window():
    result = calculate_sla("Standard", "P2", datetime(2026, 8, 17, 9), datetime(2026, 8, 17, 17, 59), calendar=CAL)
    assert not result.breached  # 1 business day = 9 business hours by default


# --- Northstar monthly cap is not a per-credit cap ---------------------------------------------

def test_monthly_cap_is_not_applied_per_credit():
    from app.data.models import Order
    order = Order(order_id="x", account_id="ACCT-001", status="BOOKED", booked_at=datetime(2026, 1, 1),
                  pickup_window_end=datetime(2026, 1, 1, 10), shipment_fee_inr=4000, carrier_fault=True, customer_fault=False)
    agreement = AgreementOverrides(service_credit_monthly_cap_inr=5000)
    decision = calculate_service_credit(order, datetime(2026, 1, 1, 13), agreement)
    assert decision.credit_inr == 400 and "per month" in decision.reason


def test_northstar_agreement_parses_monthly_cap(db):
    from app.agent.tools import ToolContext, get_agreement_overrides
    ctx = ToolContext(db=db, user=get_user_context("user-northstar-001"), snapshot_time=datetime(2026, 8, 16, 11), retriever=FixtureRetriever(db))
    overrides = get_agreement_overrides(ctx, "ACCT-001")
    assert overrides.service_credit_monthly_cap_inr == 5000 and overrides.service_credit_cap_inr is None


# --- Planner routing -----------------------------------------------------------------------------

def test_cancel_escalation_is_not_order_cancellation():
    assert extract_intent("Cancel the escalation for TKT-501").name == "escalation"


def test_credit_card_is_not_service_credit():
    assert extract_intent("Can I update the credit card on file?").name != "service_credit"


def test_late_pickup_routes_to_service_credit():
    assert extract_intent("ORD-2002 had a missed pickup, do we get anything?").name == "service_credit"


# --- Product answers -------------------------------------------------------------------------------

def test_internal_user_bulk_upload_question_is_not_authorization_error(db):
    result = _agent(db, "user-support-001").handle("What is the bulk upload CSV row limit?")
    assert "5,000" in result["answer"] and "authorized account context" not in result["answer"]


def test_csv_over_limit_is_rejected(db):
    result = _agent(db, "user-lumenworks-001").handle("Can I bulk upload a 6,000 row CSV?")
    assert "exceeds" in result["answer"]


# --- Actions cannot be executed twice -----------------------------------------------------------

def test_action_cannot_be_confirmed_twice(db):
    import pytest
    action_id = _agent(db).handle("Escalate TKT-501.")["pending_action"]["id"]
    user = get_user_context("user-northstar-001")
    confirm_action(db, action_id, user)
    with pytest.raises(ValueError):
        confirm_action(db, action_id, user)
    with pytest.raises(ValueError):
        cancel_action(db, action_id, user)


def test_action_lifecycle_is_audited(db):
    from app.data.models import AuditLog
    action_id = _agent(db).handle("Escalate TKT-501.")["pending_action"]["id"]
    cancel_action(db, action_id, get_user_context("user-northstar-001"))
    events = [row.event for row in db.query(AuditLog).all()]
    assert "action_proposed" in events and "action_cancelled" in events
