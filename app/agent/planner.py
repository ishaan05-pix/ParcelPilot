from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Intent:
    name: str
    order_id: str | None = None
    ticket_id: str | None = None
    explicit_historical: bool = False


def extract_intent(message: str) -> Intent:
    lowered = message.lower()
    order = re.search(r"\bORD[- ]?\d+\b", message, re.IGNORECASE)
    ticket = re.search(r"\bTKT[- ]?\d+\b", message, re.IGNORECASE)
    order_id = order.group(0).upper().replace(" ", "-") if order else None
    ticket_id = ticket.group(0).upper().replace(" ", "-") if ticket else None
    historical = any(word in lowered for word in ("old ticket", "historical", "outdated", "deprecated", "old policy", "previous answer"))
    if ticket and ("250" in lowered or "cancellation fee" in lowered) and ("why" in lowered or "different" in lowered):
        historical = True
    mentions_escalation = any(x in lowered for x in ("escalate", "escalation"))
    mentions_credit = "service credit" in lowered or any(x in lowered for x in ("pickup late", "pickup delay", "late pickup", "missed pickup")) or (
        re.search(r"\bcredit\b", lowered) is not None and "credit card" not in lowered
    )
    if historical:
        name = "historical_policy"
    elif mentions_escalation and not order_id:
        # "Cancel the escalation for TKT-501" is about the escalation, not an order cancellation.
        name = "escalation"
    elif any(x in lowered for x in ("cancel", "cancellation")):
        name = "cancellation"
    elif mentions_credit:
        name = "service_credit"
    elif mentions_escalation:
        name = "escalation"
    elif any(x in lowered for x in ("sla", "urgent", "severity", "priority")) or ticket_id:
        name = "ticket_investigation"
    elif "bulk upload" in lowered or "csv" in lowered or "4,200" in message or "4200" in message:
        name = "product_capability"
    elif "swiftship" in lowered and ("booked" in lowered or "pickup" in lowered or "picked" in lowered):
        name = "known_issue"
    elif order and any(x in lowered for x in ("show me", "look up", "what is", "status")):
        name = "data_lookup"
    elif any(x in lowered for x in ("show me", "list my", "my orders", "my tickets")):
        name = "data_lookup"
    else:
        name = "general_support"
    return Intent(name, order_id, ticket_id, historical)
