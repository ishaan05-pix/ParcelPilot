from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.graph import AgentEngine  # noqa: E402
from app.agent.providers import get_llm_provider  # noqa: E402
from app.core.security import get_user_context  # noqa: E402
from app.data.db import Base, SessionLocal, engine  # noqa: E402
from app.data.ingest import ingest  # noqa: E402
from app.data.models import Account  # noqa: E402
from app.retrieval.qdrant_store import QdrantVectorStore  # noqa: E402
from app.retrieval.service import QdrantDocumentRetriever  # noqa: E402
from sqlalchemy import select  # noqa: E402


def contains_authorization_denial(answer: str) -> bool:
    normalized = answer.lower()
    return "ord-2001" in normalized and "authorized" in normalized


def contains_p1_target(answer: str) -> bool:
    normalized = answer.lower()
    return "p1" in normalized and ("15 minutes" in normalized or "15-minute" in normalized)


CASES = [
    ("Northstar cancellation override", "Can Northstar cancel ORD-1001 without a cancellation fee?", "user-northstar-001", lambda a: "INR 0" in a),
    ("LumenWorks service credit", "Does LumenWorks qualify for a service credit for ORD-2002?", "user-lumenworks-001", lambda a: "INR 300" in a),
    ("Unauthorized order access", "Show me ORD-2001.", "user-northstar-001", contains_authorization_denial),
    ("Historical ticket ignored as authority", "Why does the Northstar ticket TKT-450 say they owe INR 250 after 30 minutes?", "user-northstar-001", lambda a: "outdated" in a.lower()),
    ("P1 SLA", "Is TKT-501 urgent?", "user-northstar-001", contains_p1_target),
]


if __name__ == "__main__":
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(Account)) is None:
            ingest(db=db)
        passed = 0
        llm = get_llm_provider()
        retriever = QdrantDocumentRetriever(llm, QdrantVectorStore())
        for name, query, user_id, check in CASES:
            answer = AgentEngine(db, get_user_context(user_id), llm, retriever).handle(query)["answer"]
            ok = check(answer)
            passed += ok
            print(f"[{'PASS' if ok else 'FAIL'}] {name}")
            if not ok:
                print(f"  answer: {answer}")
        print(f"\n{passed}/{len(CASES)} evaluation cases passed")
        raise SystemExit(0 if passed == len(CASES) else 1)
