from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.models import Account, Order, Ticket
from app.domain.authorization import AuthorizationError, ensure_record_access
from app.core.security import UserContext


class DataRepository:
    def __init__(self, db: Session):
        self.db = db

    def account(self, account_id: str, user: UserContext) -> Account:
        account = self.db.get(Account, account_id)
        if not account or (not user.is_internal and user.account_id != account_id):
            raise AuthorizationError("Account access denied")
        return account

    def order(self, order_id: str, user: UserContext) -> Order:
        order = self.db.get(Order, order_id)
        ensure_record_access(order, user, "order")
        return order

    def ticket(self, ticket_id: str, user: UserContext) -> Ticket:
        ticket = self.db.get(Ticket, ticket_id)
        ensure_record_access(ticket, user, "ticket")
        return ticket

    def customer_orders(self, user: UserContext) -> list[Order]:
        if user.is_internal:
            return list(self.db.scalars(select(Order).order_by(Order.order_id)))
        return list(self.db.scalars(select(Order).where(Order.account_id == user.account_id).order_by(Order.order_id)))

    def customer_tickets(self, user: UserContext) -> list[Ticket]:
        if user.is_internal:
            return list(self.db.scalars(select(Ticket).order_by(Ticket.ticket_id)))
        return list(self.db.scalars(select(Ticket).where(Ticket.account_id == user.account_id).order_by(Ticket.ticket_id)))

