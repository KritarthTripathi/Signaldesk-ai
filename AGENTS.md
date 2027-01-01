# Contributor / coding-agent instructions

- Keep tenant scope explicit in all SQL predicates and composite data keys.
- Keep LLM inference outside DB write transactions; model output is advisory only.
- Do not enable real outbound messages or calendar side effects.
- Never add secret keys, actual customer information, or fabricated metrics.
- Test both SQLite and PostgreSQL before claiming backend parity. Keep synthetic and live-model results distinct.
- Update tests, architecture, deployment and failure documentation when changing behavior.
- Run: python -m unittest discover -s tests -v; python -m eval.run.
