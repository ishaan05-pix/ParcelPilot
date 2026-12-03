from __future__ import annotations

from pathlib import Path
from dataclasses import asdict
import re

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.data.db import Base
from app.data.ingest import ingest
from app.data.models import Document
from app.domain.source_resolution import source_decision
from app.agent.providers import LLMProvider
from app.agent.graph import AgentEngine
from app.core.security import get_user_context


ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "candidate_pack" / "AI Agent Assessment - Candidate Pack"

STOPWORDS = {"the", "a", "an", "is", "are", "can", "for", "to", "of", "and", "my", "me", "does", "why", "what", "with"}


def _tokens(text):
    return {token for token in re.findall(r"[a-z0-9_-]+", text.lower()) if token not in STOPWORDS and len(token) > 1}


def lexical_search_documents_for_tests(db, query, account_id=None, include_historical=False, limit=5):
    query_tokens = _tokens(query)
    scored = []
    for doc in db.scalars(select(Document)):
        if doc.status == "DEPRECATED" and not include_historical:
            continue
        if doc.account_id and doc.account_id != account_id:
            continue
        for chunk in doc.chunks:
            overlap = len(query_tokens & _tokens(chunk.text))
            if overlap:
                score = overlap + (doc.authority_level / 100) + (0.35 if doc.account_id == account_id else 0.2)
                scored.append((score, chunk, doc))
    results = []
    for score, chunk, doc in sorted(scored, key=lambda item: item[0], reverse=True):
        if any(x["document_id"] == doc.document_id for x in results):
            continue
        result = asdict(source_decision(doc, account_id))
        result.update({"excerpt": chunk.text[:1200], "score": round(score, 3), "chunk_index": chunk.chunk_index})
        results.append(result)
        if len(results) >= limit:
            break
    return results


class FixtureProvider:
    def complete(self, messages, tools=None):
        content = messages[-1]["content"]
        marker = "Deterministic draft: "
        return content.split(marker, 1)[1].split("\nSource excerpts:", 1)[0] if marker in content else content

    def embed(self, inputs):
        return [[0.0, 1.0] for _ in inputs]


class FixtureVectorStore:
    def reset_collection(self):
        pass

    def upsert(self, records, vectors):
        pass


class FixtureRetriever:
    def __init__(self, db):
        self.db = db

    def search(self, query, account_id, include_historical, limit):
        return lexical_search_documents_for_tests(self.db, query, account_id, include_historical, limit)


def build_agent(db, user_id="user-northstar-001"):
    return AgentEngine(db, get_user_context(user_id), FixtureProvider(), FixtureRetriever(db))


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        ingest(PACK / "ParcelPilot_Assessment_Data.xlsx", PACK, session, FixtureProvider(), FixtureVectorStore())
        yield session
