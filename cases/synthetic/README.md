# Abstract benchmark

Run from the repository root; no API key needed.

```bash
python -m cases.synthetic.benchmark
python -m cases.synthetic.benchmark --sizes 5 10 15 --agents 3 --choices 2 --scenarios 4 --runs 500
python -m cases.synthetic.benchmark --families best_effort --seed 7
python -m cases.pipeline.render_guardrail_html cases/synthetic/generated_15.yaml cases/synthetic/generated_15.html
```

`--sizes` counts decision stages. Winning and best-effort families have known strategy counts, checked against synthesis on every run.
`--local-error-rate`, `--strategic-error-rate`, and `--free-stage-fraction` control proposal errors and retained choice.

| Check | Result |
| --- | --- |
| Strategy counts | Checked each run |
| LLM judge | Not applicable |
