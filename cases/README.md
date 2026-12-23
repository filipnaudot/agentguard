# Cases

Run commands from the repository root after [setup](../README.md).
Cases are grouped as `<task>/<size>`. Each size folder contains the specification, prompts, README, and results.
Shared Python tools live in the task folder; generated tools live in each size folder's `tools.yaml`.
Shared scripts live in `pipeline/`.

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
python -m cases.pipeline.generate --name warehouse_recovery --size small --family best_effort \
  --model openai/gpt-5 --agent-model openai/gpt-5-mini \
  --brief "Restore warehouse dispatch before cutoff, with uncertain carrier capacity and irreversible route commitments."
python -m cases.pipeline.benchmark --cases warehouse_recovery/small --runs 20
```

| Size | Generated actions |
| --- | ---: |
| small | 8–12 |
| medium | 16–24 |
| large | 32–48 |
| extra_large | 64–96 |

Sizes target action counts, not difficulty or synthesis time; exhaustive synthesis may be expensive for larger cases.
The existing onboarding size labels predate these generation targets.

Generation checks format and bindings and saves the full request and response in `generation.json`.
It never overwrites a case. Requested winning/best-effort structure and semantic quality remain unverified until analysis and judging.
The README ends with a compact acceptance table; pending checks stay pending.

[Abstract benchmark, no LLM](synthetic/README.md)
