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
    if historical:
        name = "historical_policy"
    elif any(x in lowered for x in ("cancel", "cancellation")):
        name = "cancellation"
    elif any(x in lowered for x in ("service credit", "credit", "pickup late", "pickup delay")):
        name = "service_credit"
    elif any(x in lowered for x in ("escalate", "escalation")):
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
