# Evaluation report

Mode: **rules** · 30/32 exact route matches (93.8%).

Mean / p95 local end-to-end processing: 1.21 / 3.284 ms.
Provider outcomes: {'ok': 25, 'guarded': 7}. Live provider calls: {}.
Replay check: True. Audit-chain check: True.

| Route | Precision | Recall | Support |
|---|---:|---:|---:|
| awaiting_reply | 92.3% | 92.3% | 13 |
| booking_offered | 100.0% | 83.3% | 6 |
| opted_out | 100.0% | 100.0% | 3 |
| parked | 85.7% | 100.0% | 6 |
| review | 100.0% | 100.0% | 4 |

## Mismatches

- n01: expected booking_offered, got awaiting_reply.
- n07: expected awaiting_reply, got parked.

## Limits

Synthetic development suite; not a holdout, model benchmark, or conversion claim.
Rules mode makes no LLM calls. In LLM mode provider failure is reported separately; fallback is not model success. Timing is one local run and not a throughput claim.
