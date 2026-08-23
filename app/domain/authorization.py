from __future__ import annotations

from typing import Any

from app.core.security import UserContext


class AuthorizationError(PermissionError):
    pass


def ensure_record_access(record: Any, user: UserContext, record_type: str) -> None:
    """Tool-layer authorization; missing records intentionally use the same privacy-safe error."""
    if not record or (not user.is_internal and getattr(record, "account_id", None) != user.account_id):
        raise AuthorizationError(f"{record_type} access denied")

