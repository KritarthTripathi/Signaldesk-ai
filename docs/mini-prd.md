# Mini PRD: SignalDesk

## Objective
A small technology consultancy receives inbound inquiries from website forms and social channels. Operators need an explainable shortlist of purchase-ready leads and a safe way to manage clarification and opt-outs.

## Users
- Intake integration: submits synthetic lead events, receives durable receipts.
- Sales operator: reviews statuses, score reasons, delivery history and audit integrity.

## Must-have
- Typed intake across two simulated channels and unique event keys.
- Match normalized email, handle or international phone across channels without silently merging conflicts.
- Accumulate explicit structured facts during a consented awaiting-reply conversation, with correction, topic and freshness limits.
- Score purchase readiness from explicit service, budget, urgency, authority and intent.
- Route hot leads to simulated booking, warm to clarification, cold to park, safety/consent issues to review/suppression.
- Reject unauthenticated and cross-tenant reads; reject unauthorized operator actions.
- Persist accepted events across restarts, bound retries and fence expired claims.
- Show lead statistics and detail in responsive UI.
- Keep outbound communications simulated, preserve audit and publish reproducible evaluation.

## Acceptance
See tests/test_system.py for executable scenarios. A local API and worker must handle a hot lead, repeated event, warm/cold route, injection safety, tenant isolation, booking conflict, opt-out and audit verification. No claims of live integration are necessary.

## Non-goals
Real Instagram messaging, CRM SaaS integrations, Google Meet calendar creation, production onboarding/IAM, model training, customer conversion prediction, and actual outbound marketing.
