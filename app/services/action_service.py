from __future__ import annotations

import json
import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.security import UserContext
from app.data.models import Action, AuditLog
from app.domain.authorization import AuthorizationError


CONFIRMATION_WORDS = {"yes", "y", "confirm", "confirmed", "create it", "do it", "proceed"}


def create_proposed_escalation(db: Session, user: UserContext, ticket_id: str, severity: str, summary: str) -> Action:
    if not user.is_internal and not user.account_id:
        raise AuthorizationError("Action access denied")
    action = Action(
        action_id=f"act_{uuid.uuid4().hex[:12]}", action_type="create_escalation", status="PROPOSED",
        account_id=user.account_id or "INTERNAL", user_id=user.user_id, target_id=ticket_id,
        payload_json=json.dumps({"ticket_id": ticket_id, "severity": severity, "summary": summary}),
        created_at=datetime.now(),
    )
    db.add(action)
    db.commit()
    db.refresh(action)
    return action


def confirm_action(db: Session, action_id: str, user: UserContext) -> dict:
    action = db.get(Action, action_id)
    if not action or (not user.is_internal and action.account_id != user.account_id):
        raise AuthorizationError("Action access denied")
    if action.status != "PROPOSED":
        raise ValueError(f"Action is {action.status} and cannot be confirmed")
    action.status = "CONFIRMED"
    action.confirmed_at = datetime.now()
    action.status = "EXECUTED"
    action.executed_at = datetime.now()
    result = {"created": True, "escalation_id": f"ESC-{uuid.uuid4().hex[:8].upper()}", "target_id": action.target_id}
    action.result_json = json.dumps(result)
    db.add(AuditLog(
        request_id=str(uuid.uuid4()), user_id=user.user_id, account_id=user.account_id,
        intent="escalation", event="action_executed", details_json=json.dumps(result), created_at=datetime.now(),
    ))
    db.commit()
    return result


def cancel_action(db: Session, action_id: str, user: UserContext) -> None:
    action = db.get(Action, action_id)
    if not action or (not user.is_internal and action.account_id != user.account_id):
        raise AuthorizationError("Action access denied")
    if action.status != "PROPOSED":
        raise ValueError(f"Action is {action.status} and cannot be cancelled")
    action.status = "CANCELLED"
    db.commit()

