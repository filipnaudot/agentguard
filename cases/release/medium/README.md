# Production release

Release Orders API 4.8 while preserving availability, acknowledged orders, and rollback.
Run from the repository root after [setup](../../../README.md); choose the model in `agents.yaml`.

```bash
python -m cases.pipeline.benchmark --cases release/medium --runs 20
python -m cases.pipeline.benchmark_synthesis --cases release/medium --runs 10
python -m cases.pipeline.render_guardrail_html cases/release/medium/spec.yaml cases/release/medium/graph.html
```

Results: `results/benchmark_results_release_medium_run.csv`.

<!-- static-validation:start -->
| Check | Result |
| --- | --- |
| Static validation | passed |
| Acyclic | True |
| Tool responses | Python response coverage requires execution tests |
| Reachable states / actions | 10/10 / 16/18 |
| Deadlocks / unsuccessful terminals | 0 / 10 |
| Longest path / step budget | 7 / 20 |
| Winning / retained strategies | 2 / 2 |
| Dominated strategies | 10 |
| Legal choices excluded / early | 8 / 4 |
| Failures | 0; see validation.json |
| LLM judge | Pending |
| Acceptance | Draft |
<!-- static-validation:end -->
