# AgentGuard

## Demo Setup

The current demo uses `autom8` to create LLM-based agents and `agentguard` for runtime monitoring.

Install the project in editable mode:

```bash
pip install -e .
```

Examples are available in the `examples` folder.

## Intended API

```python
from agentguard import TraceMonitor, load_spec, synthesize_guardrails

spec = load_spec("config.yaml")
guardrails = synthesize_guardrails(spec)

monitor = TraceMonitor(spec, guardrails)

result = monitor.process(...)
```



## Config Split
There are two YAML files on purpose.

- A runtime agent configuration for `autom8`. It contains system prompts, model settings, and tool names.
- A guardrail specification for `agentguard`.
  It also contains the booking demo inputs and simulated external responses so the scenario can be reviewed in one place.
  The workflow and agent action permissions are used for synthesis and monitoring.


## Overview of YAML Config File
- The `actions` section defines a finite-state workflow. Each action is a labeled transition from one process state to another.
- The `agents` section defines which actions each agent may perform and which process goals that agent is trying to reach.
- `from` identifies the process state in which an action may be taken.
- `to` identifies the next process state after that action is taken.
- `preconditions` are boolean guards that must be satisfied for the action to be admissible.
- `effects` are boolean fact updates that are applied after the action is accepted.
- At runtime, an action is allowed only if the acting agent may perform it, the current process state matches `from`, and the current facts satisfy the action's required facts.
- If an action is allowed, the monitor moves the process to `to` and then applies the action's `effects`.
- Because of that, the effective runtime state is not only the named process state. It is the pair `(process_state, facts)`.
- This makes the model closer to a finite-state machine with guarded transitions and boolean side effects than to a plain finite-state automaton over states alone.



## Guardrail Modes
- `basic` directly checks that an action is available to the agent and enabled by the current state and facts. It does not perform strategy synthesis.
- `centralized_best_effort` enumerates bounded joint strategies for all agents and evaluates them against the declared uncertain outcomes. A strategy is memoryless over the explicitly modeled `(process state, facts)`.
- If a joint strategy reaches every agent goal in every environment scenario, all behaviorally distinct winning strategies are retained.
- Otherwise, strategies whose successful scenarios are a strict subset of another strategy's successful scenarios are removed.
- The retained ordered histories are compiled into a prefix automaton. Runtime actions must follow at least one complete retained strategy, so actions from different strategies cannot be mixed arbitrarily.

`possible_outcomes` declares the uncertain results of an action. By default, synthesis evaluates their Cartesian product. Optional `synthesis.environment_scenarios` entries can describe correlated outcomes explicitly. The finite synthesis result is exact for this bounded model; it is not an LTL synthesizer.
