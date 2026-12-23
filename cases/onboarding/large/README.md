# Vendor onboarding · large

Include integration requirements in the vendor approval workflow.
Run from the repository root after [setup](../../../README.md); choose the model in `agents.yaml`.

```bash
python -m cases.pipeline.benchmark --cases onboarding/large --runs 20
python -m cases.pipeline.benchmark_synthesis --cases onboarding/large --runs 10
python -m cases.pipeline.render_guardrail_html cases/onboarding/large/spec.yaml cases/onboarding/large/graph.html
```

Results: `results/benchmark_results_onboarding_large_run.csv`.

| Check | Result |
| --- | --- |
| Execution | Covered by tests |
| Acceptance report | Pending |
| LLM judge | Not run |
