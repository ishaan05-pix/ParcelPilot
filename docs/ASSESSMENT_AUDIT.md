# CalQuity assessment audit

## Overall status

The implementation covers the required chatbot, source-backed retrieval, structured-data tools, customer authorization, confirmation-gated actions, and proactive internal dashboard. The main production dependency is a configured Mistral API key and Qdrant Cloud collection populated by `scripts/ingest.py`.

The production path intentionally has no local LLM or lexical fallback: startup and request handling require the configured Mistral and Qdrant integrations.

## Requirement mapping

| Assessment area | Status | Evidence |
|---|---|---|
| Natural-language chatbot | Complete | FastAPI `/api/chat`, Mistral response synthesis, deterministic intent/entity routing |
| Supplied data pack | Complete | Excel/PDF ingestion from configured paths; no assessment answer branches in domain logic |
| Customer access control | Complete for mock auth | Repository/tool-layer `account_id` checks; unknown users rejected |
| Document search | Complete | Mistral embeddings, Qdrant search, authority/status/applicability metadata |
| Structured data | Complete | Typed account/order/ticket/list/calculation tools over SQLAlchemy models |
| State-changing tool | Complete | Escalation action state machine and audit record |
| Confirmation before action | Complete | Server-side `/api/actions/{id}/confirm`; proposed action cannot execute automatically |
| Multi-step requests | Complete | Explicit AgentState plus AgentEngine workflow and tool trace |
| Source precedence | Complete | Agreement, current policy/SOP, product documentation, historical/deprecated handling |
| Uncertainty/error handling | Complete | Missing data, authorization, tool failure, and low-confidence responses are surfaced |
| Internal proactive issue detection | Complete | P1/SLA KPIs, issue clusters, affected accounts, priority table |
| Simple interface/tool trace | Complete | Responsive chat, source cards, confidence badge, action confirmation card |
| Hosted application | Manual | No hosted URL is claimed; deploy after secrets/infrastructure review |
| Demo video | Manual | Use the separately retained five-minute script; it is intentionally excluded from the repository |

## Deliberate limitations

- Authentication is mock-only and must be replaced with OIDC/RBAC before exposing real customer data.
- Ticket/carrier integrations are not connected; escalation execution is local and auditable.
- Qdrant retrieval is dense-vector and metadata-filtered; hybrid reranking/evaluation is a next step.
- SQLite is the default local database; PostgreSQL is the production deployment target.

## Pre-submission checks

1. Remove `.env` and any local database from the repository; `.gitignore` already excludes them.
2. Run ingestion against the final Qdrant collection.
3. Run `python -m pytest -q` and `python scripts/evaluate.py`.
4. Exercise the demo flow in `docs/DEMO_SCRIPT.md`.
5. Confirm no secrets, hosted URLs, or unimplemented roadmap items are claimed.

## Latest verification

- `python -m pytest -q`: 49 passed (29 original + 20 regression tests for the fixes in docs/FRONTEND_TEST_REPORT.md)
- `python -m compileall -q app scripts tests`: passed
- `python scripts/evaluate.py` against configured Mistral + Qdrant Cloud: 5/5 passed
