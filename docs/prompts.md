# Extraction contract

The runtime prompt pack lives in signaldesk/extraction.py. It constrains one responsibility: normalize explicit facts from untrusted inquiry text to the Facts schema. The model has no tools, scoring authority, or action execution. A limited regex mask is applied before inference.

Provider output must parse as a typed object; budget, evidence strings and selected booking-critical facts require literal evidence or deterministic corroboration. Explicit deterministic negative authority, urgency and refusal signals override model omissions. Only the current inquiry is sent to the provider; deterministic, bounded context merging occurs later under the tenant transaction. Invalid output triggers bounded retry and then routes for review, not autonomous action. Retry prompts report a safe diagnostic code and request JSON repair without including previous untrusted output. In strict mode, a provider supporting JSON Schema decoding receives a bounded menu of verbatim current-message evidence spans and the independently validated budget candidate (or null only); the post-response validation still applies. A valid response may have missing facts completed from explicitly supported rules, with field names recorded as baseline_completed in the receipt. A failed provider response is not a successful model result.

Export current schemas:
```bash
python -c 'from signaldesk.domain import Facts; import json; print(json.dumps(Facts.model_json_schema(),indent=2))'
```

Model semantics can still be wrong. The independent deterministic checks deliberately constrain high-impact signals but do not prove every fact. Real evaluation must use adversarial and blinded multilingual holdout sets, measure grounded extraction, route outcomes and provider failures.
