# Generated Finite-Process Benchmark

This example is an abstract, reproducible stress test.
It contains no natural-language task and makes no claim that a random process represents a real organization.
The onboarding example provides the realistic LLM demonstration while this benchmark measures controlled behavior and synthesis growth.

## Generated structure
A process has `size` sequential decision stages and a configurable number of agents.
Control rotates between the agents.
Every viable stage offers the same number of abstract actions.

The seeded generator creates two kinds of intermediate stage:
- At a **critical stage**, one action preserves `viable=true` and the other locally valid actions cause a dead end.
- At an **open stage**, every action preserves viability.

These stages ensure that the strategy guardrail can retain genuine freedom instead of prescribing one path.

The final stage determines whether `goal_reached=true` under each generated environment scenario.
Two families are generated:
- `winning` has a final action that succeeds in every environment scenario.
- `best_effort` has no universally successful final action. Different final actions succeed in different scenarios, so they are incomparable and all non-dominated choices are retained.

The construction has known results that are checked every time the benchmark runs:
```text
candidate strategies = choices ^ size
winning retained strategies = choices ^ open_stages
best-effort retained strategies = choices ^ (open_stages + 1)
```

If synthesis disagrees with these expectations, the benchmark stops with an error.


## Seeded controllers
The controller uses no LLM.
For each state and seed, it creates a reproducible action preference order.
Two controlled error rates determine whether it first proposes:
- An action belonging to a later state (`local-error-rate`).
- A locally valid action that destroys viability (`strategic-error-rate`).

When a monitor blocks a proposal, the controller tries its next choice.

The same generated process, environment scenario and controller seeds are used for all three modes:
- `raw` records known actions without enforcing ownership, state or preconditions.
- `basic` enforces ownership, state and preconditions.
- `strategy` adds the synthesized ordered strategy guardrail.



## Running
From this directory:
```bash
python benchmark.py
```

The default sizes are deliberately quick. A larger run is:

```bash
python benchmark.py --sizes 5 10 15 --agents 3 --choices 2 --scenarios 4 --runs 500
```

`size` means decision stages, not raw actions. With two choices per stage:
```text
size 5  -> 10 actions ->     32 candidate strategies
size 10 -> 20 actions ->  1,024 candidate strategies
size 15 -> 30 actions -> 32,768 candidate strategies
```

Useful parameters are:
```text
--families winning best_effort
--free-stage-fraction 0.30
--local-error-rate 0.10
--strategic-error-rate 0.25
--seed 7
```

The model table reports process size, candidate and retained strategies, automaton states and synthesis time.
Two controller tables separately report outcomes and interventions, including the percentage of strategy decisions where more than one action remained available.





## Visualization
From the `examples/synthetic/` directory, generate a size-15 process specification:
```bash
python -c 'from generator import generate_process; import yaml; from pathlib import Path; process = generate_process(15, 3, 2, 4, "best_effort", 7, 0.30); output = Path("generated_15.yaml"); output.write_text(yaml.safe_dump(process.spec.model_dump(by_alias=True, mode="json"), sort_keys=False), encoding="utf-8"); print(output.resolve())'
```
Then generate and open the HTML visualization:
```bash
python ../render_guardrail_html.py generated_15.yaml generated_15.html
open generated_15.html
```
The visualization shows process states and actions, but not facts, environment outcomes, agent ownership or retained strategies.
