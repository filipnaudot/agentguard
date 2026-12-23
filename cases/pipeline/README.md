# Generation pipeline

After [setup](../../README.md), activate your environment and put `OPENAI_API_KEY` in the repository root's `.env`.
Run from the pipeline folder:

```bash
cd cases/pipeline
python generate.py --name warehouse_recovery --size small --family winning --winning-strategies 3 --model openai/gpt-5.4 --agent-model openai/gpt-5.4-mini --brief "Design a realistic warehouse dispatch recovery case. Invent the operational details, agent roles, and meaningful alternative routes."
```

Output is saved to `cases/warehouse_recovery/small/`, relative to the repository root.
Omit `--winning-strategies` to require at least two; set it to a positive number for an exact count.
`--family best_effort` requires zero winning strategies and at least two retained alternatives.

Each draft is checked before saving. Failed format, binding, size, or strategy checks are returned to the model for repair.
After 10 total authoring attempts, generation exits with an error and saves no case.
Synthesis is limited to 100,000 strategy/scenario evaluations per attempt; overly branched drafts must be simplified.
Counts merge strategies with identical traces across all declared scenarios, within the modeled horizon and memoryless strategy class.

| File | Review |
| --- | --- |
| `README.md` | Summary and verified strategy counts; judging pending |
| `spec.yaml` | Workflow, facts, uncertainty, and goals |
| `agents.yaml` | Agent prompts and execution model |
| `tools.yaml` | Tool descriptions and simulated responses |
| `generation.json` | Authoring requests, responses, repair errors, and final strategy counts |

To verify the live run, confirm all five files exist and inspect whether the prompts and tool responses agree with the workflow.
Generation uses the model's maximum output tokens reported by LiteLLM and records the limit in `generation.json`.

Authoring instructions: [generation_prompt.md](generation_prompt.md).
A broad `--brief` gives the model more creative freedom. 
`--model` selects the author; `--agent-model` configures later benchmark runs and is not called during generation.
Sizes: `small` (8–12 actions), `medium` (16–24), `large` (32–48), `extra_large` (64–96).
