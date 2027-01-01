# Evaluation report

Mode: **rules** · 32/32 exact route matches (100.0%).

Mean / p95 local end-to-end processing: 1.152 / 2.995 ms.
Provider outcomes: {'ok': 25, 'guarded': 7}. Live provider calls: {}.
Replay check: True. Audit-chain check: True.

| Route | Precision | Recall | Support |
|---|---:|---:|---:|
| awaiting_reply | 100.0% | 100.0% | 13 |
| booking_offered | 100.0% | 100.0% | 6 |
| opted_out | 100.0% | 100.0% | 3 |
| parked | 100.0% | 100.0% | 6 |
| review | 100.0% | 100.0% | 4 |

## Mismatches

None on this suite.

## Limits

Synthetic development suite; not a holdout, model benchmark, or conversion claim.
Rules mode makes no LLM calls. In LLM mode provider failure is reported separately; fallback is not model success. Timing is one local run and not a throughput claim.
