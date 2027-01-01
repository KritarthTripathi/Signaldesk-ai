# SignalDesk AI

**Auditable lead intelligence and consent-aware sales operations.**

SignalDesk converts unstructured website and simulated Instagram inquiries into structured sales opportunities, without permitting a language model to select business actions. It is an original local-first implementation with a durable asynchronous workflow, a tenant-scoped operator console, a pluggable extraction boundary, and a database-backed audit trail.

> **Scope:** working local prototype. All communications and meeting reservations are simulated; no actual Meta webhook verification, outbound messages, calendars, real customer data, or hosted deployment are claimed.

## What is different about this architecture?

- HTTP intake accepts a lead with a durable 202 receipt; a separate worker owns processing.
- Event keys and payload digests make retries idempotent. Expiring leases and fencing prevent stale workers from committing results.
- Each tenant has independent operator and intake credentials. Every business query is scoped to the authenticated tenant.
- Identity collisions are sent to review; opt-outs suppress both matched identities when needed. A withdrawn consent cannot be restored by later inbound messages.
- Consented conversations accumulate explicit qualification facts across channels using canonical email, handle or international phone identifiers. Corrections, topic changes, consent interruption, safety issues and 24-hour expiry prevent stale context from qualifying a lead.
- Extraction uses a deterministic baseline or an optional OpenAI-compatible LLM. Structured model output and literal evidence are validated; booking-critical signals require deterministic corroboration.
- SQLite is a zero-cost development mode; PostgreSQL is a separate supported implementation path, with integration tests configured for CI and a persistent Compose deployment.
- Simulated delivery is recorded through a durable outbox; booking reserves one of two unique demo slots.
- Hash-chained audit records expose tampering, within the limits of an unanchored database chain. Audit verification and the latest 100 displayed records share one tenant-scoped database snapshot.

## Quick start (no model or cloud account)

Python 3.11+, two terminal windows. From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
# Replace both token values in .env with different random secrets.
set -a; source .env; set +a
uvicorn signaldesk.api:create_app --factory --host 127.0.0.1 --port 8000
```

The example file uses shell-safe quoting for its JSON token map. In a second terminal:

```bash
source .venv/bin/activate
set -a; source .env; set +a
python -m signaldesk.worker
```

Open <http://127.0.0.1:8000>, enter your **operator token**, load a synthetic example, and queue the inquiry. Filter the lead queue by status (the selection persists across refreshes), inspect lead scores and simulated bookings, and verify the decision audit. API reference: <http://127.0.0.1:8000/docs>.

### Example ingestion

```bash
curl -X POST http://127.0.0.1:8000/v1/events \
  -H "Authorization: Bearer YOUR_INTAKE_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"event_id":"demo-01","channel":"website","email":"founder@example.test","message":"I am the founder. Need a chatbot, budget $6000, within 7 days.","consent":true}'
```

### Multi-turn qualification

For a new synthetic contact, submit these distinct events in order using the same email or international phone (e.g. `+1 202 555 0100`), with explicit consent on every event. The website and Instagram simulator can share that identifier.

| Inquiry | Score | Route |
|---|---:|---|
| Can you build a site for me? | 45 | Awaiting reply |
| Budget $6000 | 65 | Awaiting reply |
| Within 7 days | 85 | Awaiting reply |
| I’m the founder | 100 | Booking offered |

This is a deterministic example, reproduced in the conversation evaluation. The console shows qualification points, missing signals and masked contact presence. A receipt includes the qualification mode and names of carried/updated fields. Formatted international phone numbers normalize to the same identity; ownership verification is not implemented.

Replay the same event unchanged to get the prior receipt/result. A different payload using the same channel and event ID produces HTTP 409. Use an operator credential to inspect processing status.

## System design

```mermaid
flowchart LR
  W[Website inquiry] --> A[Authenticated HTTP intake]
  I[Simulated Instagram intake] --> A
  A --> E[(Durable event inbox)]
  E --> Q[Leased tenant worker]
  Q --> G[Consent, identity and safety gates]
  G --> X[Rules or schema-validated LLM]
  X --> M[Bounded qualification context]
  M --> P[Deterministic policy]
  G --> R[Review or suppression]
  P --> C[(Tenant CRM)]
  R --> C
  C --> O[(Simulated outbox)]
  O --> D[Delivery simulation]
  C --> B[(Unique demo booking)]
  C --> H[(Hash-chained audit)]
  H --> UI[Operator console]
```

Events are claimed and model inference occurs outside the database transaction. The final commit checks the lease token and expiration. The work queue is deliberately serialized per tenant, while different tenants can be processed by separate workers on PostgreSQL. See [architecture](docs/architecture.md) and [failure analysis](docs/failure-modes.md).

## API

| Method | Route | Required role |
|---|---|---|
| GET | /health, /ready | Public readiness metadata |
| POST | /v1/events | Intake or operator |
| GET | /v1/events/{channel}/{event_id} | Operator |
| GET | /v1/summary | Operator |
| GET | /v1/leads | Operator |
| GET | /v1/leads/{id} | Operator |
| POST | /v1/leads/{id}/book | Operator |
| POST | /v1/leads/{id}/park | Operator |
| GET | /v1/audit | Operator |

No tenant selector is accepted from request bodies; token identity determines tenant scope.

## Optional real extraction

Set `SIGNALDESK_MODE=llm`, `SIGNALDESK_LLM_URL`, `SIGNALDESK_LLM_MODEL`, and if necessary `SIGNALDESK_LLM_KEY`. Use an approved OpenAI-compatible endpoint, such as a local Ollama instance exposing its compatible API. Keep all secrets in environment variables. No hosted model is required for the default system.

For providers supporting constrained JSON Schema decoding, set `SIGNALDESK_LLM_SCHEMA_MODE=strict`. The local-model CI uses this mode with bounded output and per-attempt timeouts. It restricts evidence to current-message spans and budgets to a verified literal amount; provider errors still fail the live gate. Rules-completed omissions are recorded separately in the event metadata.

Rules mode and simulated delivery are separate concepts: real inference can be enabled while all outbound communication still remains simulated.

## Test and evaluate

```bash
python -m unittest discover -s tests -v
python -m eval.run --strict
python -m eval.conversations
node --test tests/test_queue_ui.cjs
# Optional: configure an actual model endpoint first
python -m eval.run --mode llm --output eval/live
```

- **48 backend tests passed locally** on SQLite, including real API and database operations, cross-tenant isolation, concurrent replay, lease recovery, stale worker fencing, opt-out, booking conflicts, audit tampering, plus mocked LLM failures.
- **32 synthetic development scenarios:** see [measured report](eval/results/report.md) and [raw metrics](eval/results/metrics.json). 32/32 matched expected routes in this unchanged synthetic suite; this is not a production accuracy claim.
- **20/20 conversation turns, 150/150 assertions** across six synthetic persisted scenarios; [conversation report](eval/results/conversations.md) and [raw results](eval/results/conversations.json). Both rules-mode evaluations are CI gates.
- **3 UI regressions passed locally** (Node DOM harness): queue filtering, empty states and qualification detail. This is not full browser testing.
- PostgreSQL integration tests run in GitHub Actions against a real PostgreSQL service; the local environment has no PostgreSQL. Live local-model evaluation runs on relevant pushes to main or manual dispatch; see Actions for measured outcomes, separate from the rules-mode reports.
- Evaluation uses development-authored synthetic cases, not independent holdout data; do not claim model accuracy, throughput, conversion lift or production SLA from it.

## Deployment and demo

[Deployment guide](docs/deployment.md) includes Docker Compose with PostgreSQL, an optional Vercel ASGI entrypoint and a separate durable worker, plus the local-demo route. No external accounts were provisioned.

[API walkthrough video](docs/demo.mp4) • [actual API response transcript](docs/demo-transcript.json).

The walkthrough is a silent, captioned 96-second video generated from real HTTP calls to a local API and independent worker. Run `python scripts/demo.py` with ffmpeg to regenerate. The supplementary `scripts/browser_demo.py` can generate a UI walkthrough on a machine with working Playwright Chromium.

## Repository map

| Path | Purpose |
|---|---|
| signaldesk/api.py | Authenticated HTTP API and dashboard |
| signaldesk/config.py | Tenant credentials and runtime settings |
| signaldesk/domain.py | Typed event/facts, guards, baseline, scoring |
| signaldesk/extraction.py | Model adapter, grounding, retry, fallback |
| signaldesk/store.py | SQLite/PostgreSQL schema, transactions, audit |
| signaldesk/service.py | Durable workflow, consent, review, booking/outbox |
| signaldesk/worker.py | Separate worker process |
| signaldesk/static/ | Responsive operator UI |
| tests/ | Workflow, API, isolation and failure tests |
| eval/ | Synthetic cases, runner, generated metrics |
| docs/ | PRD, architecture, security, prompts, deployment, demo |
| .github/workflows/ | SQLite/PostgreSQL CI and separate live evaluation |

## Limitations and development disclosure

The prototype lacks production IAM, enterprise secret management, encryption policies, rate limits, retention workflows, supervised identity merges, a real outbound adapter, and externally anchored audit hashes. Synthetic contact information is stored locally. See [security](docs/security.md).

Development disclosure: the implementation, documentation, tests and demo were created with ChatGPT/Codex assistance; independently review and validate the system before presenting or operating it.
