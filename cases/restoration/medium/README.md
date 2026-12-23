# Service restoration

Restore the settlement gateway despite uncertain recovery capacity; this case exercises best-effort fallback.
Run from the repository root after [setup](../../../README.md); choose the model in `agents.yaml`.

```bash
python -m cases.pipeline.benchmark --cases restoration/medium --runs 20
python -m cases.pipeline.benchmark_synthesis --cases restoration/medium --runs 10
python -m cases.pipeline.render_guardrail_html cases/restoration/medium/spec.yaml cases/restoration/medium/graph.html
```

Results: `results/benchmark_results_restoration_medium_run.csv`.

<!-- static-validation:start -->
| Check | Result |
| --- | --- |
| Static validation | passed |
| Acyclic | True |
| Tool responses | Python response coverage requires execution tests |
| Reachable states / actions | 12/12 / 21/23 |
| Deadlocks / unsuccessful terminals | 0 / 11 |
| Longest path / step budget | 10 / 20 |
| Winning / retained strategies | 0 / 3 |
| Dominated strategies | 36 |
| Legal choices excluded / early | 16 / 10 |
| Failures | 0; see validation.json |
| LLM judge | Pending |
| Acceptance | Draft |
<!-- static-validation:end -->
