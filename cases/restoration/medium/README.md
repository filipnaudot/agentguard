# Service restoration

Restore the settlement gateway despite uncertain recovery capacity; this case exercises best-effort fallback.
Run from `cases/pipeline` after [setup](../../../README.md); choose the model in `agents.yaml`.

```bash
python benchmark.py --cases restoration/medium --runs 20
python benchmark_synthesis.py --cases restoration/medium --runs 10
python render_guardrail_html.py ../restoration/medium/spec.yaml ../restoration/medium/graph.html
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
