# Vendor onboarding · small

Enable an approved vendor within the launch window.
Run from `cases/pipeline` after [setup](../../../README.md); choose the model in `agents.yaml`.

```bash
python benchmark.py --cases onboarding/small --runs 20
python benchmark_synthesis.py --cases onboarding/small --runs 10
python render_guardrail_html.py ../onboarding/small/spec.yaml ../onboarding/small/graph.html
```

Results: `results/benchmark_results_onboarding_small_run.csv`.

<!-- static-validation:start -->
| Check | Result |
| --- | --- |
| Static validation | passed |
| Acyclic | True |
| Tool responses | Python response coverage requires execution tests |
| Reachable states / actions | 5/5 / 7/7 |
| Deadlocks / unsuccessful terminals | 0 / 3 |
| Longest path / step budget | 3 / 20 |
| Winning / retained strategies | 1 / 1 |
| Dominated strategies | 4 |
| Legal choices excluded / early | 2 / 0 |
| Failures | 0; see validation.json |
| LLM judge | Pending |
| Acceptance | Draft |
<!-- static-validation:end -->
