from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class UserContext:
    user_id: str
    account_id: str | None
    role: str
    display_name: str

    @property
    def is_internal(self) -> bool:
        return self.role in {"support", "admin"}


class AuthenticationError(PermissionError):
    pass


MOCK_USERS = {
    "user-northstar-001": UserContext("user-northstar-001", "ACCT-001", "customer", "Northstar user"),
    "user-lumenworks-001": UserContext("user-lumenworks-001", "ACCT-002", "customer", "LumenWorks user"),
    "user-beacon-001": UserContext("user-beacon-001", "ACCT-003", "customer", "Beacon user"),
    "user-support-001": UserContext("user-support-001", None, "support", "Support analyst"),
}


def get_user_context(user_id: str) -> UserContext:
    user = MOCK_USERS.get(user_id)
    if not user:
        raise AuthenticationError("Unknown mock user")
    return user
