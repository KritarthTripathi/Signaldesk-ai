# Architecture and decisions

## Acceptance boundary

The operator or intake credential authenticates a configured tenant. A Pydantic request bounds the channel, event key, message and identity fields. The event store commits a canonical payload digest and serialized event, then returns HTTP 202. A retry cannot create another inbox record. Changing a payload under the same key returns 409.

## Processing boundary

The worker selects the oldest available event under a tenant lock. A claim commits an attempt number, expiration and random lease token. Only the lease owner can finalize, and only before expiration. A slow/crashed worker is allowed to retry after expiration. Failed processing is requeued with exponential delay; after the configured retry limit the event is marked dead. Each tenant's inbox is serialized to preserve input ordering and consent transitions; this intentionally creates head-of-line blocking under repeated failures.

Rules recognize a bare “site” only in a bounded purchase/build phrase, so physical-site compounds (site visit, site office, site map) do not supply a web-service signal. This same rule baseline corroborates purchase intent in optional LLM mode. Authority matching treats straight and typographic apostrophes equivalently without altering evidence text. Negative authority and approval requirements take precedence; the baseline also corroborates model-proposed decision authority.

Provider inference and validation happen outside the write transaction. Optional schema-constrained decoding restricts evidence to short verbatim spans of the masked current inquiry and budget to the supported literal amount or null. Independent post-validation remains mandatory. Explicit rules can complete missing model facts; receipt metadata records completed field names without storing provider output. A short final transaction reads the current lease, re-resolves identities, applies deterministic policy and writes the lead, audit and outbox together. The model never receives database credentials or tools. Identity lookup uses normalized contact keys; two existing leads linked by one input are not merged automatically.

## Bounded conversation context

After the finalization fence and identity lookup, a consented lead in awaiting_reply may carry previously stored structured facts forward for 24 hours since its last update. Only the current message is sent to the extraction provider; raw prior text is never reintroduced to inference. Explicit changes take precedence over old values. A different recognized service, explicit new project or refusal resets context. The baseline catches explicit switches even if a model misses them. Missing consent, safety/identity failures, provider failure and terminal or expired status disable carry. Every follow-up must have its own consent.

The event receipt and hash-linked audit contain the context mode and names of carried or updated fields, not prior raw messages or contact values. The merge runs deterministically inside the fenced tenant write, without network inference.

Normalized international phones (explicit leading +, 8–15 digits, optional formatting) join the existing identity key namespace; no schema migration is necessary. Equality is a synthetic matching mechanism, not verification of contact ownership. Events without a phone retain their original canonical digest, including across upgrades.

Each worker rotates the first tenant on every polling cycle, including failed cycles. Each successful sweep attempts one event, one delivery and expiry per tenant. This reduces fixed-order latency bias without changing tenant FIFO or database locking; synchronous inference can still delay other tenants.

## Persistence and consistency

SQLite uses BEGIN IMMEDIATE and WAL is not required for correctness; a single writer limits throughput. PostgreSQL uses a per-tenant row lock for all writes. Composite primary and foreign keys encode tenant ownership; query predicates always include tenant. Tenant rows serialize identity inserts, status transitions and booking uniqueness across workers. The schema initializer takes a PostgreSQL transaction advisory lock. A separate schema migration service/role should replace initializer DDL in production.

## Audit read consistency

The audit endpoint reads the complete ordered tenant chain in one SQL statement, then verifies its hashes and projects the newest 100 entries from the same materialized rows. This provides statement-level snapshot consistency in SQLite and PostgreSQL without locking out writers to perform hashing. A concurrent append becomes visible on the next read, not halfway through verification. The public response remains newest-first with a complete-chain count and head. Whole-chain verification still takes time and memory proportional to chain length; production retention and authenticated checkpoints require additional design.

## State model

Queued -> processing -> done; processing -> queued on retry, or dead on exhaustion. An expired processing lease can be reclaimed; stale completion never mutates business data.

CRM status is independent: review, awaiting_reply, booking_offered, parked, booked, opted_out. Booked remains booked for consented non-guarded inputs. Opted-out is terminal. Human operators may park review/awaiting leads; no arbitrary state-setting endpoint exists. A safety or consent change supersedes pending output. Identity collision is an event-level review without a merged lead. Booking capacity is unique per tenant/slot.

Outbox pending -> simulated or cancelled. The simulator is a database-only transition under tenant lock. Pending output is deferred while any unresolved input could withdraw consent. Real providers need separately leased delivery, provider-managed idempotency, reconciliation of ambiguous results and verified consent.

## Operator queue

The status filter operates on the currently authenticated queue response already returned by the API. Refreshing replaces the cached rows while preserving the selected status. The visible count and distinct empty states describe the filtered response; tenant scoping remains enforced by the backend.

## Tradeoffs

- No LLM orchestration framework needed: one extraction responsibility, deterministic workflow.
- Rule corroboration favors precision over recall for high-intent leads.
- Fixed worker polling and per-tenant FIFO minimize complexity at small scale. Larger workloads need partitions, backpressure, dead-letter operations and observability.
- The audit chain detects accidental or partial changes but does not stop a privileged actor from replacing the whole chain.
