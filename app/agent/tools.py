from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.core.security import UserContext
from app.data.repositories import DataRepository
from app.domain.authorization import AuthorizationError
from app.domain.agreement_rules import AgreementOverrides, parse_agreement_overrides
from app.domain.cancellation import calculate_cancellation
from app.domain.serialization import account_dict, order_dict, ticket_dict
from app.domain.service_credit import calculate_service_credit
from app.domain.severity import classify_severity
from app.domain.sla import calculate_sla
from app.domain.source_resolution import source_decision
from app.domain.source_resolution import applicable_agreement
from app.retrieval.retriever import search_documents
from app.retrieval.service import DocumentRetriever
from app.services.action_service import create_proposed_escalation


@dataclass
class ToolContext:
    db: Session
    user: UserContext
    snapshot_time: datetime
    retriever: DocumentRetriever
    trace: list[dict[str, Any]] = field(default_factory=list)
    sources: list[dict[str, Any]] = field(default_factory=list)

    def call(self, name: str, fn: Callable[[], Any]) -> Any:
        started = time.perf_counter()
        try:
            result = fn()
            self.trace.append({"tool": name, "status": "success", "summary": _summary(name, result), "duration_ms": round((time.perf_counter() - started) * 1000, 2)})
            return result
        except AuthorizationError:
            self.trace.append({"tool": name, "status": "blocked", "summary": "Privacy-safe authorization check blocked this request.", "duration_ms": round((time.perf_counter() - started) * 1000, 2)})
            raise
        except Exception as exc:
            self.trace.append({"tool": name, "status": "error", "summary": f"Tool failed: {type(exc).__name__}", "duration_ms": round((time.perf_counter() - started) * 1000, 2)})
            raise


def _summary(name: str, result: Any) -> str:
    if name == "search_documents":
        return f"Retrieved {len(result)} metadata-ranked source excerpts."
    if name == "calculate_cancellation":
        return f"Cancellation decision: {'eligible' if result.eligible else 'not eligible'}; fee={result.fee_inr}."
    if name == "calculate_service_credit":
        return f"Service-credit decision: {result.eligible}; amount={result.credit_inr}."
    if name == "calculate_sla":
        return f"{result.severity} target={result.target_value} {result.target_unit}; breached={result.breached}."
    if isinstance(result, list):
        return f"Returned {len(result)} records scoped to the authenticated context."
    return "Completed successfully."


def search_documents_tool(ctx: ToolContext, query: str, include_historical: bool = False) -> list[dict]:
    results = ctx.call("search_documents", lambda: search_documents(ctx.db, query, ctx.user.account_id, include_historical, retriever=ctx.retriever))
    ctx.sources.extend(results)
    return results


def get_account(ctx: ToolContext, account_id: str | None = None) -> dict:
    target = account_id or ctx.user.account_id
    if not target:
        raise AuthorizationError("Account context required")
    return account_dict(ctx.call("get_account", lambda: DataRepository(ctx.db).account(target, ctx.user)))


def get_order(ctx: ToolContext, order_id: str) -> dict:
    return order_dict(ctx.call("get_order", lambda: DataRepository(ctx.db).order(order_id, ctx.user)))


def get_ticket(ctx: ToolContext, ticket_id: str) -> dict:
    return ticket_dict(ctx.call("get_ticket", lambda: DataRepository(ctx.db).ticket(ticket_id, ctx.user)))


def get_customer_orders(ctx: ToolContext) -> list[dict]:
    return [order_dict(x) for x in ctx.call("get_customer_orders", lambda: DataRepository(ctx.db).customer_orders(ctx.user))]


def get_customer_tickets(ctx: ToolContext) -> list[dict]:
    return [ticket_dict(x) for x in ctx.call("get_customer_tickets", lambda: DataRepository(ctx.db).customer_tickets(ctx.user))]


def get_agreement_overrides(ctx: ToolContext, account_id: str) -> AgreementOverrides:
    def load() -> AgreementOverrides:
        if not ctx.user.is_internal and ctx.user.account_id != account_id:
            raise AuthorizationError("Agreement access denied")
        agreement = applicable_agreement(ctx.db, account_id)
        return parse_agreement_overrides(agreement.content if agreement else None)
    return ctx.call("get_applicable_agreement", load)


def calculate_cancellation_tool(ctx: ToolContext, order: dict, agreement: AgreementOverrides | None = None) -> Any:
    return ctx.call("calculate_cancellation", lambda: calculate_cancellation(ctx.db.get(__import__("app.data.models", fromlist=["Order"]).Order, order["order_id"]), agreement))


def calculate_service_credit_tool(ctx: ToolContext, order: dict, agreement: AgreementOverrides | None = None) -> Any:
    model = __import__("app.data.models", fromlist=["Order"]).Order
    return ctx.call("calculate_service_credit", lambda: calculate_service_credit(ctx.db.get(model, order["order_id"]), ctx.snapshot_time, agreement))


def calculate_sla_tool(ctx: ToolContext, ticket: dict, severity: str, account: dict, agreement: AgreementOverrides | None = None) -> Any:
    return ctx.call("calculate_sla", lambda: calculate_sla(account["plan"], severity, datetime.fromisoformat(ticket["created_at"]), ctx.snapshot_time, agreement))


def create_escalation_tool(ctx: ToolContext, ticket: dict, severity: str, summary: str) -> Any:
    return ctx.call("create_escalation", lambda: create_proposed_escalation(ctx.db, ctx.user, ticket["ticket_id"], severity, summary))
