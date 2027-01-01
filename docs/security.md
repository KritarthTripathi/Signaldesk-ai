# Security and privacy

| Boundary | Current safeguard | Remaining risk / next control |
|---|---|---|
| HTTP | Bearer tokens; unique minimum-length credentials; roles | Static token map; rotate tokens, integrate OIDC/JWT and secret manager, API rate limits |
| Tenant | Tenant from credential, not payload; scoped SQL, composite keys | App-enforced isolation; add PostgreSQL RLS, least-privilege runtime roles and penetration tests |
| Identity | Canonical email/handle; conflicting links require review | Not proof of contact ownership; add verification and audited merge workflow |
| LLM | No tools, masked untrusted text, validated schema, evidence checks, conservative business rules | Regex redaction and injection detection incomplete; model might infer unsupported semantic fields; do not send sensitive data |
| Consent | Explicit boolean, suppression persists, pending delivery cancelled | Boolean is a prototype; record legal consent provenance/purpose and verify opt-out across providers |
| Data storage | Local SQLite or PostgreSQL; masked response contact fields, no raw text in audit | Inbox and CRM contain raw contact/payload data; encrypt at rest, control backups/retention, implement erasure |
| Audit | Hash-linked sequence under tenant lock; verification endpoint | Privileged writer can rewrite entire chain; anchor periodic signed checkpoints externally |
| Outbound | Simulation only; no live adapter | Real external effects require signed webhooks, provider idempotency and reconciliation |

The UI holds the operator token only in page memory. It is not written to localStorage or the database. API docs expose route schemas but not credentials. Request body and header logging must remain disabled at reverse proxies. Event ID strings appear in request paths; keep them opaque, never embed PII.

Never treat these controls as a certification, regulatory compliance statement, or production security assessment.
