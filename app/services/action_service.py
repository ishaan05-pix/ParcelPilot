from __future__ import annotations

import json
import uuid
from datetime import datetime

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.security import UserContext
from app.data.models import Action, AuditLog
from app.domain.authorization import AuthorizationError


def _audit(db: Session, user: UserContext, event: str, details: dict) -> None:
    db.add(AuditLog(
        request_id=str(uuid.uuid4()), user_id=user.user_id, account_id=user.account_id,
        intent="escalation", event=event, details_json=json.dumps(details), created_at=datetime.now(),
    ))


def _claim(db: Session, action_id: str, new_status: str, **values) -> bool:
    """Move a PROPOSED action to new_status atomically, so a double click cannot execute it twice."""
    result = db.execute(
        update(Action)
        .where(Action.action_id == action_id, Action.status == "PROPOSED")
        .values(status=new_status, **values)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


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
    _audit(db, user, "action_proposed", {"action_id": action.action_id, "ticket_id": ticket_id, "severity": severity})
    db.commit()
    db.refresh(action)
    return action


def confirm_action(db: Session, action_id: str, user: UserContext) -> dict:
    action = db.get(Action, action_id)
    if not action or (not user.is_internal and action.account_id != user.account_id):
        raise AuthorizationError("Action access denied")
    now = datetime.now()
    if not _claim(db, action_id, "EXECUTED", confirmed_at=now, executed_at=now):
        db.rollback()
        db.refresh(action)
        raise ValueError(f"Action is {action.status} and cannot be confirmed")
    result = {"created": True, "escalation_id": f"ESC-{uuid.uuid4().hex[:8].upper()}", "target_id": action.target_id}
    db.execute(update(Action).where(Action.action_id == action_id).values(result_json=json.dumps(result)).execution_options(synchronize_session=False))
    _audit(db, user, "action_executed", {"action_id": action_id, **result})
    db.commit()
    db.refresh(action)
    return result


def cancel_action(db: Session, action_id: str, user: UserContext) -> None:
    action = db.get(Action, action_id)
    if not action or (not user.is_internal and action.account_id != user.account_id):
        raise AuthorizationError("Action access denied")
    if not _claim(db, action_id, "CANCELLED"):
        db.rollback()
        db.refresh(action)
        raise ValueError(f"Action is {action.status} and cannot be cancelled")
    _audit(db, user, "action_cancelled", {"action_id": action_id, "target_id": action.target_id})
    db.commit()
    db.refresh(action)

