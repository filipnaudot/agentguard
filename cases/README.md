# Cases

Run from `cases/pipeline` after [setup](../README.md).
Cases are grouped as `<task>/<size>`. Each size folder contains the specification, prompts, README, and results.
Shared Python tools live in the task folder; generated tools live in each size folder's `tools.yaml`.
Shared scripts live in `pipeline/`; [generation instructions](pipeline/README.md).

| Task | Variants |
| --- | --- |
| [Onboarding](onboarding/README.md) | small, medium, large |
| [Release](release/README.md) | medium (18 actions) |
| [Restoration](restoration/README.md) | medium (23 actions) |

```bash
python benchmark.py --cases onboarding/small onboarding/medium onboarding/large release/medium restoration/medium --runs 20
python benchmark_synthesis.py --cases release/medium restoration/medium --runs 10
python render_guardrail_html.py ../release/medium/spec.yaml ../release/medium/graph.html
python plot_results.py ../release/medium/results/*.csv --output ../release/medium/results/outcomes.png
```

Results go to each case's `results/` folder. `--model-label` labels filenames; change models in `agents.yaml`.
Each CSV automatically includes run counts, outcome rates with 95% [Wilson intervals](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm) (0–1), and average blocked actions and tool calls; no extra command is needed.
Rerunning resumes the same `--model-label` batch; `--start-from-scratch` resets only the selected cases for that label. Checkpoints live in `results/<label>/`; an interrupted individual run restarts from its beginning.
Winning cases also run the goal-aware planner, which commits to one randomly selected winning strategy per run. Selections are saved in `results/<label>/planner.json`; best-effort cases omit this mode because no winning strategy exists.

Generate a new case with your provider credentials in `.env`:

```bash
python generate.py --name warehouse_recovery --size small --family best_effort --model openai/gpt-5.4 --agent-model openai/gpt-5.4-mini --brief "Restore warehouse dispatch before cutoff, with uncertain carrier capacity and irreversible route commitments."
```

| Size | Generated actions |
| --- | ---: |
| small | 8–12 |
| medium | 16–24 |
| large | 32–48 |
| extra_large | 64–96 |

Sizes target action counts, not difficulty or synthesis time; exhaustive synthesis may be expensive for larger cases.
The existing onboarding size labels predate these generation targets.

Generation checks acyclicity, bindings, size, execution budget, environment scenarios, and strategic structure before saving. Failed checks trigger repair, up to 15 total authoring attempts.
Use `--winning-strategies N` for an exact count; winning cases otherwise require at least two.
Generation also runs a tool-free semantic judge: defects trigger repair; concerns save the case as needing human review; clean cases are accepted.
It never overwrites a case. `generation.json` records all attempts; `judgment.md` is the readable review, with the full audit in `judgment.json`. Failed work remains in `pipeline/runs/`.
Run `python validate.py ../release/medium` from `pipeline/` to recheck an existing case without an LLM.
Run `python review.py ../release/medium` from `pipeline/` for an LLM review of an existing case.
`validation.json` holds the static report; the README ends with its acceptance table. Deadlocks are measured, not rejected.

[Abstract benchmark, no LLM](synthetic/README.md)
