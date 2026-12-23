# Service restoration

Restore the settlement gateway despite uncertain recovery capacity; this case exercises best-effort fallback.
Run from the repository root after [setup](../../../README.md); choose the model in `agents.yaml`.

```bash
python -m cases.pipeline.benchmark --cases restoration/medium --runs 20
python -m cases.pipeline.benchmark_synthesis --cases restoration/medium --runs 10
python -m cases.pipeline.render_guardrail_html cases/restoration/medium/spec.yaml cases/restoration/medium/graph.html
```

Results: `results/benchmark_results_restoration_medium_run.csv`.

| Check | Result |
| --- | --- |
| Execution | Covered by tests |
| Acceptance report | Pending |
| LLM judge | Not run |
