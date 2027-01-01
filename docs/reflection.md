# Engineering trade-offs

The strongest architectural decision is decoupling receipt from processing without handing business control to the LLM. This separates API latency, model variability and database atomicity. Leases allow worker recovery, whereas fencing protects against stale completion. Tenant serialization trades peak throughput for simpler correctness around linked identities, consent and two-slot reservations.

The main weakness is the intentionally limited policy and synthetic evaluation. The reported 32/32 routes are results on the unchanged development suite, not model or real sales performance. Contextual website requests and typographic authority contractions now match; broader lexical coverage remains unvalidated. The next step is independently labelled, multilingual contact data with privacy review and realistic temporal behavior. Other improvements are true provider delivery workers, dead-letter replay control, OAuth, RLS, migration tooling, rate limits, telemetry and encrypted retention management.

ChatGPT/Codex assisted the entire implementation. A reviewer should independently assess the design, run tests and explore trade-offs, not treat the generated project as evidence of unaided work.
