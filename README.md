# ParcelPilot AI Support Agent

ParcelPilot is an evidence-first AI support system for a fictional logistics platform. It answers customer questions using the supplied policy PDFs, agreements, product guide, Excel operational data, and deterministic business rules. It also provides an internal proactive-issue dashboard.

## Features

- Natural-language chat for cancellations, service credits, ticket investigation, SLA, known issues, and account-scoped lookups.
- Metadata-aware document search with current/agreement precedence and historical/deprecated handling.
- Typed tools: document search, account/order/ticket lookup, customer lists, cancellation, service credit, SLA, and escalation proposal.
- Backend-enforced customer authorization; no prompt-only security.
- Human confirmation before escalation execution, with action state and audit record.
- Snapshot-anchored calculations at `2026-08-16 11:00 Asia/Kolkata` loaded from the workbook README.
- Tool trace, source excerpts, authority labels, confidence, loading/error states, and responsive UI.
- Internal dashboard for P1 alerts, SLA risk/breach, issue clusters, and priority queue.

## Stack and structure

Python 3.12+ (the pinned dependency set also supports the current Python 3.14 environment), FastAPI, Pydantic, SQLAlchemy, SQLite/PostgreSQL, Mistral, Qdrant, pandas/openpyxl, pypdf, and a static frontend. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```text
app/        API, agent workflow, domain rules, data, retrieval, services
frontend/   static chat and internal dashboard
scripts/    ingest and evaluation commands
tests/      domain, agent, authorization, and action regression tests
docs/       architecture, product, AI usage, deployment notes
```

## Setup

```bash
python -m pip install -r requirements.txt
python scripts/ingest.py
uvicorn app.main:app --reload
```

Or:

```bash
docker compose up --build
```

Copy `.env.example` to `.env`, then set `MISTRAL_API_KEY` and `QDRANT_URL`. Business-hour and business-day SLA targets count only support business hours (default Monday–Friday 09:00–18:00, set with `BUSINESS_HOURS_START`, `BUSINESS_HOURS_END`, `BUSINESS_WEEKDAYS`); plain minute/hour targets such as Enterprise P1 "30 minutes, 24x7" run on wall-clock time. The application intentionally fails startup when either production integration is missing. Never commit secrets.

For local Qdrant, run `docker compose up qdrant -d` and keep `QDRANT_URL=http://localhost:6333`. Mistral embeddings are required during ingestion and Mistral chat is required during requests.

## Tests and evaluation

```bash
pytest -q
python scripts/evaluate.py
```

The regression suite covers the supplied examples plus authorization, missing data, unknown fault, source handling, known issues, SLA overrides, and action confirmation.

## Assessment handoff

- [Assessment audit and submission checklist](docs/ASSESSMENT_AUDIT.md)

Agreement-specific cancellation, credit, and SLA rules are parsed from the supplied active agreement documents during ingestion/runtime resolution. The domain services do not contain customer-specific answer branches.

## Demo queries

- `Can Northstar cancel ORD-1001 without a cancellation fee?`
- `Why does the Northstar ticket TKT-450 say they owe INR 250 after 30 minutes?`
- `Does LumenWorks qualify for a service credit for ORD-2002?`
- `The SwiftShip driver picked up my order 10 minutes ago but it still says BOOKED.`
- `Is TKT-501 urgent?`
- `Escalate TKT-501.` Then confirm in the action card, or say `Cancel the escalation for TKT-501` to withdraw an unconfirmed proposal.
- `Show me ORD-2001.` while acting as the Northstar user to see the privacy-safe denial.

## Source reliability and security

Active signed agreements override current general policy; current policy/SOP overrides current product guidance where relevant; historical tickets are context only; deprecated policy is excluded from current decisions. Record access is checked in the repository/tool layer using the authenticated mock context. Retrieved PDF text cannot change system rules or execute code.

## Deployment and limitations

The project is Docker-ready for a Mistral API key and local or hosted Qdrant. No external deployment URL is claimed. Production hardening would add real auth/RBAC, PostgreSQL migrations, ticket/carrier integrations, managed secrets, and richer tracing. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/PRODUCT.md](docs/PRODUCT.md).

## AI tool usage

See [docs/AI_TOOL_USAGE.md](docs/AI_TOOL_USAGE.md) for the required disclosure.
