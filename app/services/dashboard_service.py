from __future__ import annotations

from collections import Counter, defaultdict

from sqlalchemy.orm import Session

from app.agent.tools import ToolContext
from app.core.security import UserContext
from app.data.repositories import DataRepository
from app.domain.severity import classify_severity
from app.domain.sla import calculate_sla
from app.domain.serialization import ticket_dict
from app.domain.agreement_rules import parse_agreement_overrides
from app.domain.source_resolution import applicable_agreement
from app.agent.graph import snapshot_time


def build_dashboard(db: Session) -> dict:
    user = UserContext("user-support-001", None, "support", "Support analyst")
    tickets = DataRepository(db).customer_tickets(user)
    results = []
    clusters: dict[str, list[str]] = defaultdict(list)
    for ticket in tickets:
        severity, reason = classify_severity(ticket.subject + " " + ticket.description)
        account = ticket.account
        agreement = applicable_agreement(db, account.account_id)
        overrides = parse_agreement_overrides(agreement.content if agreement else None)
        sla = calculate_sla(account.plan, severity, ticket.created_at, snapshot_time(db), overrides)
        is_open = ticket.status.lower() != "closed"
        # A closed ticket's first response is not tracked in the data pack, so its age says nothing
        # about a live SLA; only open tickets count toward risk/breach KPIs and active clusters.
        item = {**ticket_dict(ticket), "severity": severity, "severity_reason": reason, "sla": {"target_value": sla.target_value, "target_unit": sla.target_unit, "breached": is_open and sla.breached, "risk": is_open and sla.risk, "elapsed_minutes": round(sla.elapsed_minutes, 1), "closed": not is_open}, "account_name": account.account_name}
        results.append(item)
        if not is_open:
            continue
        key = "security" if severity == "P1" and "key" in ticket.subject.lower() else ("shipment_creation" if "shipment" in ticket.subject.lower() else ("bulk_upload" if "bulk" in ticket.subject.lower() else "operational_support"))
        clusters[key].append(ticket.ticket_id)
    counts = Counter(x["severity"] for x in results if not x["sla"]["closed"])
    return {"snapshot_time": snapshot_time(db).isoformat(sep=" "), "kpis": {"p1_count": counts.get("P1", 0), "sla_risks": sum(x["sla"]["risk"] and not x["sla"]["breached"] for x in results), "sla_breaches": sum(x["sla"]["breached"] for x in results), "open_tickets": sum(x["status"] == "open" for x in results)}, "issue_clusters": [{"cluster": key, "ticket_ids": ids, "count": len(ids)} for key, ids in sorted(clusters.items(), key=lambda pair: -len(pair[1]))], "tickets": sorted(results, key=lambda x: (x["sla"]["closed"], x["severity"], not x["sla"]["breached"], x["ticket_id"]))}
