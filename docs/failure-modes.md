# Failure modes and validation

| Failure | Behavior | Evidence |
|---|---|---|
| Duplicate HTTP request | Same digest returns existing receipt | Concurrent replay tests |
| Reused key / changed data | HTTP 409 | Conflict and API demo |
| Sustained tenant backlog | Rotate the first tenant per cycle while retaining one event attempt per tenant | Two-tenant backlog regression |
| Worker crash | Durable inbox lease expires and can be reclaimed | Lease recovery test |
| Late worker commits | Rejected by fencing token and deadline | Stale worker test |
| Processing exception | Bounded retry, then dead record | Dead-letter test |
| Model malformed / timeout | Retry, then manual review | Mock transport tests |
| Ambiguous physical-site words | No web-service purchase signal for a bare site or site compounds such as site visit or site map | Contextual web request regression tests |
| Typographic authority contractions or negated authority | Match equivalent apostrophe characters while retaining source evidence; negation and approval requirements prevent booking | Authority regression and mocked LLM corroboration tests |
| Prompt injection phrases | Review before provider | Guard test |
| Identity collision | Manual review, no silent merge | Collision test |
| Opt-out with pending messages | Cancel pending, prohibit later delivery | Consent tests |
| Concurrent booking requests | Tenant transaction and unique slot | Slot conflict test |
| Concurrent audit append | Displayed entries and verification are computed from one complete tenant-scoped statement snapshot | Deterministic interleaved writer regression |
| Corrupted audit record | Full-chain verification fails even if corruption predates the 100-entry display window | Tamper and older-entry regression tests |
| Database inaccessible | Readiness 503; accepted data recoverable on DB restore | Readiness implementation; outage not fault-injected |

No external delivery is made. Retrying an actual third-party API would require provider deduplication and reconciliation, which is out of scope.

## Verification status
SQLite unit/integration tests and local HTTP + worker walkthrough ran during build. PostgreSQL service CI and optional model evaluation are provided but not executed here. Browser UI source was built; automated browser walkthrough could not run because this environment has no usable Chromium binary. The included API walkthrough uses genuine local HTTP responses instead.
