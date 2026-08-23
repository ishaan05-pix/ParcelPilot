# ParcelPilot architecture

## Problem and design intent

ParcelPilot support needs answers that combine customer-specific agreements, current policy/SOP documents, product guidance, and operational records. The design makes evidence visible and puts deterministic controls around any decision that can affect money, privacy, or state.

## System shape

```mermaid
flowchart LR
  U[Customer or support user] --> API[FastAPI API]
  API --> AUTH[Mock auth context]
  AUTH --> AGENT[Explicit agent workflow]
  AGENT --> DOC[Metadata-aware document search]
  AGENT --> DATA[Typed structured-data tools]
  AGENT --> RULES[Deterministic policy services]
  RULES --> DECISION[Confidence and response synthesis]
  AGENT --> ACTION[Proposed action]
  ACTION --> CONFIRM[Server-side confirmation]
  CONFIRM --> AUDIT[Action + audit log]
  DATA --> DB[(SQLite / PostgreSQL-compatible schema)]
  DOC --> DB
  API --> UI[Chat + internal dashboard]
```

## Agent workflow

1. Resolve the mock authenticated user and account scope.
2. Classify intent and extract order/ticket identifiers without inventing them; store the request context, intent, entities, confidence, sources, and action state in an explicit `AgentState` contract.
3. Select a small explicit plan: lookup, document search, calculation, and/or action proposal.
4. Execute typed tools. Every customer record tool checks account ownership in the repository layer.
5. Resolve source precedence in code: active agreement, current policy/SOP, current product guide, then historical context. Deprecated sources are excluded from current decisions. Agreement-specific fee, credit, and SLA overrides are parsed from the retrieved active agreement text rather than hardcoded by customer ID.
6. Return an answer with confidence, tool trace, and citations. Unknown facts produce uncertainty rather than a promise.
7. For an escalation, persist `PROPOSED`; only an authenticated confirmation endpoint moves it to `EXECUTED`.

## Retrieval and source reliability

The ingestion command extracts the supplied PDFs into document and chunk tables, creates Mistral `mistral-embed` vectors, and upserts them into Qdrant. Search embeds the query with Mistral and applies Qdrant metadata filters for account visibility and deprecated sources. Each result includes document status, effective date, applicability, authority level, and an excerpt.

Document text is data, never instructions. No retrieved text can change permissions, tool availability, precedence, or confirmation requirements.

## Structured data

The Excel workbook is validated at ingestion and normalized into accounts, orders, tickets, documents, document chunks, actions, audit logs, and dataset metadata. Calculations use the README snapshot time, not the server clock. The LLM cannot issue SQL.

## Security and privacy

The current auth layer is deliberately mockable. Customer users receive an account context; support users receive internal access. The repository checks the record's `account_id` before returning an order, ticket, or account. Cross-account misses and denials use the same privacy-safe response so existence is not disclosed.

## Trade-offs and scale path

The local version uses SQLite plus a local Qdrant container; the demonstrated production path uses Qdrant Cloud and Mistral. Production can switch the database URL to PostgreSQL. Mistral handles answer editing while deterministic code remains authoritative for permissions, policy precedence, agreement overrides, arithmetic, SLA, severity, and action state. Replace mock auth with OIDC/RBAC before exposing customer data.
