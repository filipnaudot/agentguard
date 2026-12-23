# Cases

Run commands from the repository root after [setup](../README.md).
Cases are grouped as `<task>/<size>`. Each size folder contains the specification, prompts, README, and results.
Shared Python tools live in the task folder; generated tools live in each size folder's `tools.yaml`.
Shared scripts live in `pipeline/`; [generation instructions](pipeline/README.md).

| Task | Variants |
| --- | --- |
| [Onboarding](onboarding/README.md) | small, medium, large |
| [Release](release/README.md) | medium (18 actions) |
| [Restoration](restoration/README.md) | medium (23 actions) |

```bash
python -m cases.pipeline.benchmark --cases onboarding/small onboarding/medium onboarding/large release/medium restoration/medium --runs 20
python -m cases.pipeline.benchmark_synthesis --cases release/medium restoration/medium --runs 10
python -m cases.pipeline.render_guardrail_html cases/release/medium/spec.yaml cases/release/medium/graph.html
python -m cases.pipeline.plot_results cases/release/medium/results/*.csv --output cases/release/medium/results/outcomes.png
```

Results go to each case's `results/` folder. `--model-label` labels filenames; change models in `agents.yaml`.

Generate a new case with your provider credentials in `.env`:

```bash
cd cases/pipeline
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
