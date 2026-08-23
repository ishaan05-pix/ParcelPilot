from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.models import Document


@dataclass(frozen=True)
class SourceDecision:
    document_id: str
    filename: str
    document_type: str
    status: str
    effective_date: str | None
    account_id: str | None
    authority_level: int
    applicability: str
    citation: str


def applicable_sources(db: Session, account_id: str | None = None, include_historical: bool = False) -> list[Document]:
    docs = list(db.scalars(select(Document)))
    result = []
    for doc in docs:
        if doc.account_id and doc.account_id != account_id:
            continue
        if not include_historical and doc.status == "DEPRECATED":
            continue
        result.append(doc)
    return sorted(result, key=lambda d: (-d.authority_level, d.effective_date or datetime.min), reverse=False)


def rank_source(doc: Document, account_id: str | None) -> tuple[int, int]:
    applicable = 1 if doc.account_id is None or doc.account_id == account_id else 0
    return (applicable, doc.authority_level)


def source_decision(doc: Document, account_id: str | None = None) -> SourceDecision:
    applicability = "account-specific" if doc.account_id else "general"
    return SourceDecision(
        document_id=doc.document_id, filename=doc.filename, document_type=doc.document_type,
        status=doc.status, effective_date=doc.effective_date.date().isoformat() if doc.effective_date else None,
        account_id=doc.account_id, authority_level=doc.authority_level, applicability=applicability,
        citation=f"{doc.filename} ({doc.status}, authority {doc.authority_level})",
    )


def applicable_agreement(db: Session, account_id: str | None) -> Document | None:
    if not account_id:
        return None
    return db.scalar(
        select(Document).where(
            Document.account_id == account_id,
            Document.document_type == "customer_agreement",
            Document.status == "ACTIVE",
        )
    )
