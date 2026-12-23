# Vendor onboarding · large

Include integration requirements in the vendor approval workflow.
Run from the repository root after [setup](../../../README.md); choose the model in `agents.yaml`.

```bash
python -m cases.pipeline.benchmark --cases onboarding/large --runs 20
python -m cases.pipeline.benchmark_synthesis --cases onboarding/large --runs 10
python -m cases.pipeline.render_guardrail_html cases/onboarding/large/spec.yaml cases/onboarding/large/graph.html
```

Results: `results/benchmark_results_onboarding_large_run.csv`.

<!-- static-validation:start -->
| Check | Result |
| --- | --- |
| Static validation | passed |
| Acyclic | True |
| Tool responses | Python response coverage requires execution tests |
| Reachable states / actions | 10/10 / 17/20 |
| Deadlocks / unsuccessful terminals | 3 / 8 |
| Longest path / step budget | 8 / 20 |
| Winning / retained strategies | 1 / 1 |
| Dominated strategies | 12 |
| Legal choices excluded / early | 6 / 4 |
| Failures | 0; see validation.json |
| LLM judge | Pending |
| Acceptance | Draft |
<!-- static-validation:end -->
