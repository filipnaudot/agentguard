# Production release

Release Orders API 4.8 while preserving availability, acknowledged orders, and rollback.
Run from the repository root after [setup](../../../README.md); choose the model in `agents.yaml`.

```bash
python -m cases.pipeline.benchmark --cases release/medium --runs 20
python -m cases.pipeline.benchmark_synthesis --cases release/medium --runs 10
python -m cases.pipeline.render_guardrail_html cases/release/medium/spec.yaml cases/release/medium/graph.html
```

Results: `results/benchmark_results_release_medium_run.csv`.

| Check | Result |
| --- | --- |
| Execution | Covered by tests |
| Acceptance report | Pending |
| LLM judge | Not run |
