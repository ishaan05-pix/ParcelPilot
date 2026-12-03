"""Regression tests for bugs fixed after the initial assessment submission."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.agent.graph import AgentEngine
from app.api import main as api
from app.core.security import get_user_context
from app.data.db import get_db
from app.data.ingest import embed_in_batches, parse_bool
from tests.conftest import FixtureProvider, FixtureRetriever


def _agent(db, user_id="user-northstar-001", provider=None):
    return AgentEngine(db, get_user_context(user_id), provider or FixtureProvider(), FixtureRetriever(db))


# --- Stale pending action -------------------------------------------------------------------

def test_pending_action_not_reattached_to_unrelated_reply(db):
    first = _agent(db).handle("Escalate TKT-501.")
    assert first["pending_action"]["status"] == "PROPOSED"
    follow_up = _agent(db).handle("Can Northstar cancel ORD-1001 without a cancellation fee?")
    assert follow_up["pending_action"] is None


# --- LLM failure must not lose the deterministic answer --------------------------------------

class FailingProvider(FixtureProvider):
    def complete(self, messages, tools=None):
        raise RuntimeError("provider down")


def test_synthesis_failure_returns_deterministic_draft(db):
    result = _agent(db, provider=FailingProvider()).handle("Can Northstar cancel ORD-1001 without a cancellation fee?")
    assert "INR 0" in result["answer"]


# --- Unknown fault flags stay unknown ---------------------------------------------------------

def test_parse_bool_blank_is_unknown_not_false():
    assert parse_bool("") is None
    assert parse_bool("   ") is None
    assert parse_bool("unknown") is None
    assert parse_bool(False) is False
    assert parse_bool("FALSE") is False
    assert parse_bool("True") is True


def test_embeddings_are_batched():
    calls = []

    class Recorder:
        def embed(self, inputs):
            calls.append(len(inputs))
            return [[0.0] for _ in inputs]

    vectors = embed_in_batches(Recorder(), [str(i) for i in range(40)], batch_size=16)
    assert len(vectors) == 40 and calls == [16, 16, 8]


# --- API: no default identities, no silent internal access -----------------------------------

def _client(db):
    api.app.dependency_overrides[get_db] = lambda: db
    return TestClient(api.app)  # not used as a context manager, so startup (Mistral/Qdrant) is skipped


def test_dashboard_requires_explicit_internal_user(db):
    client = _client(db)
    try:
        assert client.get("/api/internal/dashboard").status_code == 422
        assert client.get("/api/internal/dashboard", params={"user_id": "user-northstar-001"}).status_code == 403
        assert client.get("/api/internal/dashboard", params={"user_id": "user-support-001"}).status_code == 200
    finally:
        api.app.dependency_overrides.clear()


def test_chat_and_actions_require_user_id(db):
    client = _client(db)
    try:
        assert client.post("/api/chat", json={"message": "Show me ORD-1001"}).status_code == 422
        assert client.post("/api/actions/act_x/confirm", json={"confirmation": "yes"}).status_code == 422
        assert client.post("/api/actions/act_x/cancel", json={}).status_code == 422
    finally:
        api.app.dependency_overrides.clear()


def test_unknown_api_route_is_404_not_frontend(db):
    client = _client(db)
    try:
        assert client.get("/api/does-not-exist").status_code == 404
        assert client.get("/").status_code == 200
    finally:
        api.app.dependency_overrides.clear()
