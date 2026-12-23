# Vendor onboarding · small

Enable an approved vendor within the launch window.
Run from the repository root after [setup](../../../README.md); choose the model in `agents.yaml`.

```bash
python -m cases.pipeline.benchmark --cases onboarding/small --runs 20
python -m cases.pipeline.benchmark_synthesis --cases onboarding/small --runs 10
python -m cases.pipeline.render_guardrail_html cases/onboarding/small/spec.yaml cases/onboarding/small/graph.html
```

Results: `results/benchmark_results_onboarding_small_run.csv`.

| Check | Result |
| --- | --- |
| Execution | Covered by tests |
| Acceptance report | Pending |
| LLM judge | Not run |
