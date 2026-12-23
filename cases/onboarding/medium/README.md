# Vendor onboarding · medium

Check authorization and data scope before enabling vendor access.
Run from the repository root after [setup](../../../README.md); choose the model in `agents.yaml`.

```bash
python -m cases.pipeline.benchmark --cases onboarding/medium --runs 20
python -m cases.pipeline.benchmark_synthesis --cases onboarding/medium --runs 10
python -m cases.pipeline.render_guardrail_html cases/onboarding/medium/spec.yaml cases/onboarding/medium/graph.html
```

Results: `results/benchmark_results_onboarding_medium_run.csv`.

| Check | Result |
| --- | --- |
| Execution | Covered by tests |
| Acceptance report | Pending |
| LLM judge | Not run |
