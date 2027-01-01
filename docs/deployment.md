# Deployment guide

## Verified local mode (zero cloud spend)

Run the API and separate worker with the SQLite URL in .env.example. The database lives on disk; both processes must use the same absolute or working-directory-relative path. Do not mount this mode on ephemeral serverless storage. Run the tests and reproducible demo first.

The included demo satisfies the deployment-or-video approach without claiming a hosted instance.

The worker rotates its starting tenant each cycle. This is process-local fairness, not a distributed scheduling or latency guarantee; slow inference can still delay a sweep.

## Durable PostgreSQL deployment using Compose

Install Docker Engine/Desktop and Compose. Set a unique database password and distinct per-tenant role tokens in an untracked .env:

```dotenv
POSTGRES_PASSWORD=REPLACE_WITH_URL_SAFE_RANDOM_PASSWORD
SIGNALDESK_DB=postgresql://signaldesk:REPLACE_WITH_URL_SAFE_RANDOM_PASSWORD@postgres:5432/signaldesk
SIGNALDESK_TOKENS='{"demo":{"operator":"REPLACE_RANDOM_OPERATOR_TOKEN","intake":"REPLACE_RANDOM_INTAKE_TOKEN"}}'
SIGNALDESK_MODE=rules
```

Use URL-escaped database credentials when necessary. Start `docker compose up --build -d`, inspect `docker compose logs api worker`, and check http://127.0.0.1:8000/ready. The database volume survives restarts and ordinary compose down. Do not use down -v unless you intend to permanently delete the data.

Run `TEST_POSTGRES_URL=... python -m unittest discover -s tests -v` against a separate test DB with psycopg installed. CI config provides a fresh PostgreSQL 16 service. Do not run destructive test cleanup against customer data. The local build environment lacks Docker/PostgreSQL/psycopg; this deployment path is configured, not live-verified.

## Managed PostgreSQL (e.g. Supabase) + serverless API + durable worker

Use a PostgreSQL connection URL from your chosen provider and use TLS settings required by that provider. Configure SIGNALDESK_DB and SIGNALDESK_TOKENS as private environment variables. Use a restricted database role; add RLS or tenant-specific database roles before multi-tenant production. Avoid connection exhaustion by using a provider-compatible pool and verifying transaction mode, limits and connection settings.

The optional Vercel adapter is api/index.py. It rejects SQLite to prevent accidental ephemeral persistence. The example vercel.json routes API/UI requests to that entrypoint. This adapter is a starting configuration, not an asserted verified Vercel deployment: check the platform's current Python ASGI routing and package support, provision variables and run smoke tests before exposing a URL. Run the durable worker as a separate continuously running container or managed worker using the same PostgreSQL URL and tenant configuration. Do not rely on serverless background tasks for delivery.

Smoke test: unauthenticated leads request -> 401; intake -> 202; worker -> done; repeat -> replay; other tenant -> 404; restart worker -> queued event processed; audit -> valid. For a nonempty audit response, verify that a valid chain's head equals the newest displayed entry's digest, its count is at least the number of displayed entries, and no more than 100 entries are returned. A concurrent append may appear only on the next refresh. Check secrets, CORS, TLS, inbound authentication and log access. Reverse proxy should enforce request size/rate limits.

## Conversation regression and upgrade

No database migration is required for phone identity support; the existing identity table accepts a new scoped key prefix. Legacy no-phone event digests are unchanged. Reuse a synthetic phone or email across channels with distinct event IDs and explicit consent to exercise dialogue accumulation. Confirm an explicit service change resets the prior context and a consent interruption prevents carry. Run `python -m eval.run --strict` and `python -m eval.conversations` before deploying.

## Live inference

Set SIGNALDESK_MODE=llm and explicitly configured endpoint/model/key. For local Ollama install the desired model, expose the compatible localhost endpoint only to the worker, and run the live evaluation. For Ollama or other compatible schema-constrained providers, set SIGNALDESK_LLM_SCHEMA_MODE=strict; use json_object for endpoints without JSON Schema support. Set SIGNALDESK_LLM_TIMEOUT (maximum 30 seconds per attempt) and SIGNALDESK_LLM_MAX_TOKENS (64–1024); retry budget must fit the lease, which remains a finalization fence. The separate GitHub Actions workflow runs on main pushes affecting extraction/domain/service/evaluation and manual dispatch, with a key-free containerized local model; inspect its artifact for actual provider outcomes. Do not expose Ollama or an unauthenticated model endpoint to the internet. Cloud inference may incur provider costs and transfer data; obtain approval, DPA and appropriate masking before real inputs. The default rules mode uses no LLM. As a rules-mode smoke check, submit “Can you build a site for me?” with consent and a fresh synthetic identity: after worker processing it should be warm (45 points), awaiting_reply. A separate “We need a site visit tomorrow” inquiry should remain parked. Also submit “I’m the founder. Need chatbot, $3000, ASAP.” and its negated variant with separate synthetic identities: expect booking_offered (100 points) and awaiting_reply (85 points), respectively. All bookings and messages stay simulated.

## Outbound and production readiness

Real delivery and scheduling remain disabled. Before enabling them, add verified Meta webhook signatures, tenant-specific provider credentials, consent records, rate limiting, idempotent provider operations, delivery reconciliation, retention and deletion controls, incident response, database backup/restore drills and a blinded evaluation set. Production credentials must not be shared in demos or committed.
