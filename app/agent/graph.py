from __future__ import annotations

import json
import logging
import re
import uuid
from dataclasses import asdict
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.planner import Intent, extract_intent
from app.agent.providers import LLMProvider, synthesize_answer
from app.agent.state import AgentState
from app.agent.tools import (
    ToolContext,
    calculate_cancellation_tool,
    calculate_service_credit_tool,
    calculate_sla_tool,
    create_escalation_tool,
    get_account,
    get_agreement_overrides,
    get_customer_orders,
    get_customer_tickets,
    get_order,
    get_ticket,
    search_documents_tool,
)
from app.core.security import UserContext
from app.data.models import Action, DatasetMeta
from app.domain.authorization import AuthorizationError
from app.domain.severity import classify_severity
from app.domain.serialization import account_dict
from app.domain.source_resolution import applicable_sources
from app.retrieval.service import DocumentRetriever
from app.services.action_service import cancel_action


logger = logging.getLogger("parcelpilot.agent")


def snapshot_time(db: Session) -> datetime:
    value = db.get(DatasetMeta, "snapshot_time")
    if not value:
        return datetime(2026, 8, 16, 11, 0)
    raw = value.value.replace(" Asia/Kolkata", "")
    return datetime.fromisoformat(raw)


def _account_label(ctx: UserContext, db: Session) -> dict[str, Any]:
    if ctx.is_internal:
        return {"user_id": ctx.user_id, "role": ctx.role, "account_id": None, "label": "Internal support"}
    account = db.get(__import__("app.data.models", fromlist=["Account"]).Account, ctx.account_id)
    return {"user_id": ctx.user_id, "role": ctx.role, "account_id": ctx.account_id, "label": account.account_name if account else ctx.account_id}


def _format_target(value: int, unit: str) -> str:
    label = unit.replace("_", " ")
    if value == 1 and label.endswith("s"):
        label = label[:-1]
    if value != 1 and not label.endswith("s"):
        label += "s"
    return f"{value} {label}"


class AgentEngine:
    def __init__(self, db: Session, user: UserContext, llm_provider: LLMProvider, retriever: DocumentRetriever):
        self.db = db
        self.user = user
        self.llm_provider = llm_provider
        self.state = AgentState(user_context=user)
        self.ctx = ToolContext(db=db, user=user, snapshot_time=snapshot_time(db), retriever=retriever)
        self.created_action: Action | None = None

    def handle(self, message: str) -> dict[str, Any]:
        intent = extract_intent(message)
        self.state.intent = intent.name
        self.state.entities = {"order_id": intent.order_id, "ticket_id": intent.ticket_id}
        try:
            if intent.name == "cancellation":
                answer, confidence = self._cancellation(intent, message)
            elif intent.name == "service_credit":
                answer, confidence = self._service_credit(intent, message)
            elif intent.name == "ticket_investigation":
                answer, confidence = self._ticket(intent, message)
            elif intent.name == "escalation":
                answer, confidence = self._escalation(intent, message)
            elif intent.name == "product_capability":
                answer, confidence = self._product(message)
            elif intent.name == "known_issue":
                answer, confidence = self._known_issue(message)
            elif intent.name == "historical_policy":
                answer, confidence = self._historical(intent, message)
            elif intent.name == "data_lookup":
                answer, confidence = self._lookup(message, intent)
            else:
                answer, confidence = self._general(message)
        except AuthorizationError:
            answer, confidence = "I can’t provide that record because it is outside your authorized account context.", "high"
        except Exception:
            logger.exception("Agent workflow failed for intent %s", intent.name)
            answer, confidence = "I couldn’t retrieve the required operational data right now, so I can’t safely determine the answer.", "low"
        pending = self._pending_action()
        try:
            answer = synthesize_answer(self.llm_provider, message, answer, self._unique_sources())
        except Exception:
            # The deterministic draft is authoritative; the LLM only rewrites it for clarity.
            # If the rewrite fails, return the draft instead of failing the whole request.
            logger.exception("Answer synthesis failed; returning deterministic draft")
        self.state.final_answer = answer
        self.state.confidence = confidence
        self.state.retrieved_sources = self._unique_sources()
        self.state.proposed_action = pending
        self.state.confirmation_required = pending is not None
        return {
            "answer": answer, "confidence": confidence, "sources": self._unique_sources(),
            "tool_trace": self.ctx.trace, "pending_action": pending,
            "request_id": str(uuid.uuid4()), "account_context": _account_label(self.user, self.db),
        }

    def _require_order(self, intent: Intent) -> dict[str, Any] | None:
        if not intent.order_id:
            return None
        return get_order(self.ctx, intent.order_id)

    def _cancellation(self, intent: Intent, message: str) -> tuple[str, str]:
        if not intent.order_id:
            return "Please provide the order ID so I can check its status and calculate the applicable cancellation fee.", "medium"
        order = self._require_order(intent)
        account = get_account(self.ctx, order["account_id"])
        search_documents_tool(self.ctx, "current cancellation SOP customer agreement cancellation fee", False)
        agreement = get_agreement_overrides(self.ctx, order["account_id"])
        decision = calculate_cancellation_tool(self.ctx, order, agreement)
        if not decision.eligible:
            suffix = " Use the return-to-origin workflow." if decision.workflow == "return-to-origin" else ""
            return f"No. {decision.reason}{suffix}", "high"
        return f"Yes. {decision.reason} Account: {account['account_name']}. Applicable fee: INR {decision.fee_inr}.", "high"

    def _service_credit(self, intent: Intent, message: str) -> tuple[str, str]:
        if not intent.order_id:
            return "Please provide the order ID so I can verify the pickup window, timing, and fault fields.", "medium"
        order = self._require_order(intent)
        account = get_account(self.ctx, order["account_id"])
        search_documents_tool(self.ctx, "failed pickup service credit threshold amount current SOP agreement", False)
        agreement = get_agreement_overrides(self.ctx, order["account_id"])
        decision = calculate_service_credit_tool(self.ctx, order, agreement)
        if decision.eligible is None:
            return f"I can’t safely promise a service credit. {decision.reason}", "low"
        if not decision.eligible and decision.delay_hours is not None and decision.delay_hours <= 0:
            return f"Not eligible. {decision.reason}", "high"
        if not decision.eligible:
            return f"Not eligible under the available data. Delay was {decision.delay_hours:g} hours versus the applicable threshold of more than {decision.threshold_hours:g} hours, and all required fault conditions must be satisfied.", "high"
        approval = " Manager approval is required." if decision.approval_required else ""
        return f"Eligible for INR {decision.credit_inr}. Delay was {decision.delay_hours:g} hours, exceeding the applicable threshold of more than {decision.threshold_hours:g} hours. {decision.reason}{approval}", "high"

    def _ticket(self, intent: Intent, message: str) -> tuple[str, str]:
        if not intent.ticket_id:
            return "Please provide a ticket ID or describe the issue so I can investigate it.", "medium"
        ticket = get_ticket(self.ctx, intent.ticket_id)
        account = get_account(self.ctx, ticket["account_id"])
        severity, severity_reason = classify_severity(ticket["subject"] + " " + ticket["description"])
        search_documents_tool(self.ctx, "current support policy severity first response target", False)
        if account["contract_file"]:
            search_documents_tool(self.ctx, f"{account['account_name']} agreement support target", False)
        agreement = get_agreement_overrides(self.ctx, ticket["account_id"])
        sla = calculate_sla_tool(self.ctx, ticket, severity, account, agreement)
        escalation = " Immediate escalation is recommended." if severity == "P1" else ""
        breach = " The response target is already breached." if sla.breached else (" This is approaching its response target." if sla.risk else "")
        return f"{intent.ticket_id} is {severity}. {severity_reason} {account['account_name']} target: {_format_target(sla.target_value, sla.target_unit)}. {sla.reason}{breach}{escalation}", "high"

    def _escalation(self, intent: Intent, message: str) -> tuple[str, str]:
        if not intent.ticket_id:
            return "Please provide the ticket ID to prepare an escalation.", "medium"
        ticket = get_ticket(self.ctx, intent.ticket_id)
        if re.search(r"\b(cancel|withdraw|undo|revoke|stop)\b", message, re.IGNORECASE):
            return self._withdraw_escalation(intent.ticket_id)
        account = get_account(self.ctx, ticket["account_id"])
        severity, reason = classify_severity(ticket["subject"] + " " + ticket["description"])
        action = create_escalation_tool(self.ctx, ticket, severity, reason)
        self.created_action = action
        return f"I prepared a {severity} escalation for {intent.ticket_id} ({account['account_name']}). {reason} No state-changing action has executed yet. Please confirm with the action card or POST /api/actions/{action.action_id}/confirm.", "high"

    def _withdraw_escalation(self, ticket_id: str) -> tuple[str, str]:
        proposals = list(self.db.scalars(
            select(Action).where(Action.action_type == "create_escalation", Action.target_id == ticket_id, Action.status == "PROPOSED", Action.user_id == self.user.user_id)
        ))
        if not proposals:
            return f"There is no pending (unconfirmed) escalation for {ticket_id} to withdraw. An escalation that has already executed cannot be undone from chat; contact the support team to reverse it.", "high"
        for action in proposals:
            self.ctx.call("cancel_escalation", lambda action_id=action.action_id: cancel_action(self.db, action_id, self.user))
        return f"Withdrew {len(proposals)} pending escalation proposal(s) for {ticket_id}. Nothing had been executed, and no new escalation was created.", "high"

    def _product(self, message: str) -> tuple[str, str]:
        search_documents_tool(self.ctx, "bulk upload supported CSV row limit KI-208 workaround", False)
        rows = re.search(r"(\d{1,3}(?:,\d{3})+|\d+)\s*-?\s*rows?", message, re.IGNORECASE)
        if self.user.is_internal and not self.user.account_id:
            return "Bulk Upload is available on Growth and Enterprise (not Standard) with a documented limit of 5,000 rows per CSV. KI-208 reports intermittent failures above approximately 3,000 rows; the workaround is to split files below 3,000 rows. Tell me the customer account or ticket ID to check a specific plan.", "medium"
        account = get_account(self.ctx)
        if account["plan"] == "Standard":
            return "Bulk Upload is not included on the Standard plan.", "high"
        row_count = int(rows.group(1).replace(",", "")) if rows else None
        if row_count and row_count > 5000:
            return f"A {row_count:,}-row CSV exceeds the documented 5,000-row Bulk Upload limit for {account['plan']}. Split it into files below 3,000 rows (KI-208 reports intermittent failures above approximately 3,000 rows).", "high"
        if row_count and row_count <= 3000:
            return f"A {row_count:,}-row CSV is within the documented 5,000-row limit for {account['plan']} and below the approximately 3,000-row threshold where KI-208 failures have been reported.", "high"
        if row_count and row_count <= 5000:
            return f"A {row_count:,}-row CSV is within the documented 5,000-row limit for {account['plan']}. However, KI-208 reports intermittent failures above approximately 3,000 rows. Split the upload into files below 3,000 rows; individual shipment creation is unaffected.", "high"
        return f"Bulk Upload supports up to 5,000 rows for {account['plan']}. Please provide the row count if you need a specific assessment; above approximately 3,000 rows, KI-208 may cause intermittent failures.", "high"

    def _known_issue(self, message: str) -> tuple[str, str]:
        search_documents_tool(self.ctx, "SwiftShip pickup confirmation webhook delay KI-211", False)
        return "This matches known issue KI-211: SwiftShip pickup-confirmation webhooks can arrive up to 20 minutes late. A parcel may be physically collected while ParcelPilot still shows BOOKED. Verify carrier status or wait through the delay window before concluding that pickup failed.", "high"

    def _historical(self, intent: Intent, message: str) -> tuple[str, str]:
        ticket_id = intent.ticket_id
        if ticket_id:
            ticket = get_ticket(self.ctx, ticket_id)
            search_documents_tool(self.ctx, "current cancellation policy agreement cancellation fee", False)
            search_documents_tool(self.ctx, "historical ticket outdated resolution cancellation fee", True)
            agreement = get_agreement_overrides(self.ctx, ticket["account_id"])
            override_note = "The active agreement supplies customer-specific overrides." if agreement.cancellation_fee_waived else "No cancellation-fee waiver was found in the active agreement."
            return f"The historical resolution in {ticket_id} is context only and is not current policy. Current source precedence gives an active signed customer agreement priority over the current SOP. {override_note} That is why the historical answer is outdated and must not be treated as current policy.", "high"
        return "I can compare a historical answer with the current source pack, but I need the ticket ID or the specific issue.", "medium"

    def _lookup(self, message: str, intent: Intent) -> tuple[str, str]:
        if intent.order_id:
            order = get_order(self.ctx, intent.order_id)
            return f"{intent.order_id} is {order['status']} for the authorized account. Carrier: {order['carrier']}; booked at {order['booked_at']}.", "high"
        if intent.ticket_id:
            ticket = get_ticket(self.ctx, intent.ticket_id)
            return f"{intent.ticket_id}: {ticket['subject']} ({ticket['status']}).", "high"
        if "order" in message.lower():
            orders = get_customer_orders(self.ctx)
            return "Your authorized orders: " + ", ".join(f"{x['order_id']} ({x['status']})" for x in orders), "high"
        tickets = get_customer_tickets(self.ctx)
        return "Your authorized tickets: " + ", ".join(f"{x['ticket_id']} ({x['status']})" for x in tickets), "high"

    def _general(self, message: str) -> tuple[str, str]:
        search_documents_tool(self.ctx, message, False)
        if not self.ctx.sources:
            return "The supplied source pack does not contain enough information to answer this confidently. Please provide an order or ticket ID, or describe the issue in more detail.", "low"
        return "I found relevant supplied documentation, but I need an order ID, ticket ID, or a more specific question to apply it safely.", "medium"

    def _unique_sources(self) -> list[dict[str, Any]]:
        unique = {}
        for source in self.ctx.sources:
            unique[source["filename"]] = source
        return list(unique.values())

    def _pending_action(self) -> dict[str, Any] | None:
        # Only surface an action proposed by *this* request. Re-surfacing the user's latest
        # PROPOSED action on every reply attached old confirmation cards to unrelated answers.
        action = self.created_action
        if not action or action.status != "PROPOSED":
            return None
        payload = json.loads(action.payload_json)
        return {"id": action.action_id, "type": action.action_type, "status": action.status, "target_id": action.target_id, "summary": f"{payload['severity']} escalation for {payload['ticket_id']}: {payload['summary']}"}
