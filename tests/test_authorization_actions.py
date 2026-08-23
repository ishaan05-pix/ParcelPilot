from app.agent.graph import AgentEngine
from app.core.security import get_user_context
from tests.conftest import FixtureProvider, FixtureRetriever
from app.services.action_service import confirm_action
from app.data.models import Action


def test_cross_account_order_is_blocked(db):
    result = AgentEngine(db, get_user_context("user-northstar-001"), FixtureProvider(), FixtureRetriever(db)).handle("Show me ORD-2001.")
    assert "authorized account context" in result["answer"]
    assert not any("ORD-2001" in str(x) for x in result.get("sources", []))


def test_customer_cannot_read_cross_account_ticket(db):
    result = AgentEngine(db, get_user_context("user-northstar-001"), FixtureProvider(), FixtureRetriever(db)).handle("Is TKT-505 urgent?")
    assert "authorized account context" in result["answer"]


def test_escalation_is_proposed_not_executed(db):
    result = AgentEngine(db, get_user_context("user-northstar-001"), FixtureProvider(), FixtureRetriever(db)).handle("Escalate TKT-501.")
    assert result["pending_action"]["status"] == "PROPOSED"
    assert db.query(Action).filter_by(status="EXECUTED").count() == 0


def test_proposed_action_requires_explicit_confirmation(db):
    result = AgentEngine(db, get_user_context("user-northstar-001"), FixtureProvider(), FixtureRetriever(db)).handle("Escalate TKT-501.")
    action = db.get(Action, result["pending_action"]["id"])
    assert action.status == "PROPOSED"
    assert action.status != "EXECUTED"


def test_confirm_executes_scoped_action(db):
    result = AgentEngine(db, get_user_context("user-northstar-001"), FixtureProvider(), FixtureRetriever(db)).handle("Escalate TKT-501.")
    action_id = result["pending_action"]["id"]
    outcome = confirm_action(db, action_id, get_user_context("user-northstar-001"))
    assert outcome["created"]
    assert db.get(Action, action_id).status == "EXECUTED"


def test_other_customer_cannot_confirm_action(db):
    result = AgentEngine(db, get_user_context("user-northstar-001"), FixtureProvider(), FixtureRetriever(db)).handle("Escalate TKT-501.")
    try:
        confirm_action(db, result["pending_action"]["id"], get_user_context("user-lumenworks-001"))
    except PermissionError:
        pass
    else:
        raise AssertionError("cross-account confirmation unexpectedly succeeded")
