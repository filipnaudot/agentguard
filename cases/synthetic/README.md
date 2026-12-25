# Abstract benchmark

Run from `cases/synthetic` after [setup](../../README.md); no API key needed.

```bash
python benchmark.py
python benchmark.py --sizes 5 10 15 --agents 3 --choices 2 --scenarios 4 --runs 500
python benchmark.py --families best_effort --seed 7
python ../pipeline/render_guardrail_html.py generated_15.yaml generated_15.html
```

`--sizes` counts decision stages. Winning and best-effort families have known strategy counts, checked against synthesis on every run.
`--local-error-rate`, `--strategic-error-rate`, and `--free-stage-fraction` control proposal errors and retained choice.

| Check | Result |
| --- | --- |
| Strategy counts | Checked each run |
| LLM judge | Not applicable |
