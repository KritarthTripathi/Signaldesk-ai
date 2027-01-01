# Conversation evaluation

20/20 turns passed across 6 scenarios.
150/150 assertions passed. Audit valid: True.

| Scenario | Turn | Passed | Route | Score | Context |
|---|---:|---|---|---:|---|
| cross-channel-progress | 1 | True | awaiting_reply | 45 | fresh |
| cross-channel-progress | 2 | True | awaiting_reply | 65 | continued |
| cross-channel-progress | 3 | True | awaiting_reply | 85 | continued |
| cross-channel-progress | 4 | True | booking_offered | 100 | continued |
| negative-corrections | 1 | True | awaiting_reply | 85 | fresh |
| negative-corrections | 2 | True | awaiting_reply | 35 | continued |
| negative-corrections | 3 | True | awaiting_reply | 50 | continued |
| negative-corrections | 4 | True | awaiting_reply | 35 | continued |
| topic-switch | 1 | True | awaiting_reply | 85 | fresh |
| topic-switch | 2 | True | awaiting_reply | 45 | reset |
| topic-switch | 3 | True | awaiting_reply | 60 | continued |
| consent-interruption | 1 | True | awaiting_reply | 85 | fresh |
| consent-interruption | 2 | True | review | 15 | fresh |
| consent-interruption | 3 | True | parked | 15 | fresh |
| terminal-suppression | 1 | True | awaiting_reply | 85 | fresh |
| terminal-suppression | 2 | True | opted_out | 0 | fresh |
| terminal-suppression | 3 | True | opted_out | 100 | fresh |
| explicit-new-project | 1 | True | awaiting_reply | 85 | fresh |
| explicit-new-project | 2 | True | awaiting_reply | 45 | reset |
| explicit-new-project | 3 | True | parked | 0 | reset |

Synthetic development regression; not a holdout or live-model benchmark.
