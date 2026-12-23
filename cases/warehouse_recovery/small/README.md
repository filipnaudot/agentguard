# Dispatch Recovery

A warehouse team must recover a priority shipment after a scanner outage by choosing a reliable dispatch route that still reaches customer release.

Run from the repository root:

```bash
python -m cases.pipeline.benchmark --cases warehouse_recovery/small --runs 20
python -m cases.pipeline.render_guardrail_html cases/warehouse_recovery/small/spec.yaml cases/warehouse_recovery/small/graph.html
```

| Check | Result |
| --- | --- |
| Format and bindings | Passed |
| Strategy analysis | Pending |
| LLM judge | Pending |
| Acceptance | Draft |
