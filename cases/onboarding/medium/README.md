# Vendor onboarding · medium

Check authorization and data scope before enabling vendor access.
Run from the repository root after [setup](../../../README.md); choose the model in `agents.yaml`.

```bash
python -m cases.pipeline.benchmark --cases onboarding/medium --runs 20
python -m cases.pipeline.benchmark_synthesis --cases onboarding/medium --runs 10
python -m cases.pipeline.render_guardrail_html cases/onboarding/medium/spec.yaml cases/onboarding/medium/graph.html
```

Results: `results/benchmark_results_onboarding_medium_run.csv`.

<!-- static-validation:start -->
| Check | Result |
| --- | --- |
| Static validation | passed |
| Acyclic | True |
| Tool responses | Python response coverage requires execution tests |
| Reachable states / actions | 8/8 / 13/16 |
| Deadlocks / unsuccessful terminals | 0 / 8 |
| Longest path / step budget | 6 / 20 |
| Winning / retained strategies | 1 / 1 |
| Dominated strategies | 9 |
| Legal choices excluded / early | 5 / 1 |
| Failures | 0; see validation.json |
| LLM judge | Pending |
| Acceptance | Draft |
<!-- static-validation:end -->
