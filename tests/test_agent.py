from tests.conftest import build_agent


def ask(db, message, user_id="user-northstar-001"):
    return build_agent(db, user_id).handle(message)


def test_northstar_cancel_answer(db):
    result = ask(db, "Can Northstar cancel ORD-1001 without a cancellation fee?")
    assert "INR 0" in result["answer"] and "agreement" in result["answer"].lower()


def test_lumenworks_cancel_fee(db):
    result = ask(db, "Can LumenWorks cancel ORD-2001?", "user-lumenworks-001")
    assert "INR 250" in result["answer"]


def test_beacon_cancel(db):
    result = ask(db, "Can Beacon cancel ORD-3001?", "user-beacon-001")
    assert "INR 0" in result["answer"]


def test_lumenworks_credit(db):
    result = ask(db, "Does LumenWorks qualify for a service credit for ORD-2002?", "user-lumenworks-001")
    assert "INR 300" in result["answer"] and "Eligible" in result["answer"]


def test_picked_up_answer(db):
    result = ask(db, "Can Northstar cancel ORD-1002?")
    assert "return-to-origin" in result["answer"]


def test_historical_answer(db):
    result = ask(db, "Why does the Northstar ticket TKT-450 say they owe INR 250 after 30 minutes?")
    assert "historical" in result["answer"].lower() and "outdated" in result["answer"].lower()


def test_product_known_issue(db):
    result = ask(db, "Is a 4,200 row CSV supported for LumenWorks?", "user-lumenworks-001")
    assert "5,000" in result["answer"] and "3,000" in result["answer"]


def test_swiftship_known_issue(db):
    result = ask(db, "The SwiftShip driver picked up my order 10 minutes ago but it still says BOOKED.")
    assert "KI-211" in result["answer"] and "20 minutes" in result["answer"]


def test_p1_ticket(db):
    result = ask(db, "Is TKT-501 urgent?")
    assert "P1" in result["answer"] and "15 minutes" in result["answer"]


def test_security_ticket(db):
    result = ask(db, "Is TKT-505 urgent?", "user-support-001")
    assert "P1" in result["answer"]


def test_missing_order_id(db):
    result = ask(db, "Can I cancel my shipment?")
    assert "order ID" in result["answer"]
